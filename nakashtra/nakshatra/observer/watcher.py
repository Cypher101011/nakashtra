"""
Watcher - Central Observer Orchestrator
========================================

The watcher is the central coordinator for observation.
It orchestrates hooks, sanitization, and writing to committed memory.

CRITICAL: The watcher records everything but understands nothing.
No inference. No classification. No filtering by importance.
"""

import logging
import threading
import queue
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone

from nakshatra.observer.observation import Observation, ObservationKind
from nakshatra.observer.sanitizer import Sanitizer
from nakshatra.observer.wal import WriteAheadLog

logger = logging.getLogger(__name__)


class WatcherConfig:
    """Configuration for watcher."""
    def __init__(
        self,
        producer_id: str,
        enable_hooks: bool = True,
        queue_size: int = 10000,
        batch_size: int = 100,
        flush_interval_sec: float = 1.0,
        wal_dir: str = "./wal",
    ):
        self.producer_id = producer_id
        self.enable_hooks = enable_hooks
        self.queue_size = queue_size
        self.batch_size = batch_size
        self.flush_interval_sec = flush_interval_sec
        self.wal_dir = wal_dir


class Watcher:
    """
    Omniscient but powerless observer orchestrator.
    
    Responsibilities:
    - Register and coordinate hooks
    - Receive observations from hooks
    - Apply sanitization
    - Write to WAL for durability
    - Forward to committed memory
    
    NOT responsible for:
    - Inference or reasoning
    - Classification or correlation
    - Importance filtering
    - Decision making
    
    Design principle: "Camera, not detective"
    """
    
    def __init__(
        self,
        config: WatcherConfig,
        sanitizer: Sanitizer,
        wal: WriteAheadLog,
        memory_writer: Optional['ObservationWriter'] = None,
    ):
        self.config = config
        self.sanitizer = sanitizer
        self.wal = wal
        self.memory_writer = memory_writer
        
        # Observation queue for async processing
        self._queue: queue.Queue = queue.Queue(maxsize=config.queue_size)
        
        # Background worker
        self._worker_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # Stats
        self._stats = {
            "observations_received": 0,
            "observations_written": 0,
            "observations_dropped": 0,
            "queue_full_count": 0,
        }
        self._stats_lock = threading.Lock()
        
        # Start worker if hooks enabled
        if config.enable_hooks:
            self._start_worker()
        
        logger.info(
            f"Watcher initialized: producer={config.producer_id}, "
            f"queue_size={config.queue_size}"
        )
    
    def _start_worker(self):
        """Start background worker thread."""
        self._worker_thread = threading.Thread(
            target=self._worker_loop,
            name="watcher-worker",
            daemon=True,
        )
        self._worker_thread.start()
        logger.info("Watcher worker started")
    
    def _worker_loop(self):
        """Background worker that processes observation queue."""
        batch = []
        
        while not self._stop_event.is_set():
            try:
                # Try to get with timeout
                try:
                    obs = self._queue.get(
                        timeout=self.config.flush_interval_sec
                    )
                    batch.append(obs)
                except queue.Empty:
                    pass
                
                # Flush batch if size reached or timeout
                if len(batch) >= self.config.batch_size:
                    self._flush_batch(batch)
                    batch = []
                elif batch and self._stop_event.is_set():
                    # Final flush on shutdown
                    self._flush_batch(batch)
                    batch = []
                    
            except Exception as e:
                logger.exception(f"Error in watcher worker: {e}")
        
        # Final flush
        if batch:
            self._flush_batch(batch)
        
        logger.info("Watcher worker stopped")
    
    def _flush_batch(self, batch: List[Observation]):
        """Flush batch of observations to WAL and memory."""
        for obs in batch:
            try:
                # Write to WAL (durable)
                self.wal.append(obs)
                
                # Write to memory if writer available
                if self.memory_writer:
                    self.memory_writer.write_committed(obs)
                
                with self._stats_lock:
                    self._stats["observations_written"] += 1
                    
            except Exception as e:
                logger.error(
                    f"Failed to write observation {obs.observation_id}: {e}"
                )
    
    def emit(self, observation: Observation):
        """
        Emit an observation (called by hooks).
        
        Args:
            observation: Observation to emit
        """
        with self._stats_lock:
            self._stats["observations_received"] += 1
        
        # Try to enqueue
        try:
            self._queue.put_nowait(observation)
        except queue.Full:
            # Queue full - drop observation with warning
            with self._stats_lock:
                self._stats["observations_dropped"] += 1
                self._stats["queue_full_count"] += 1
            
            logger.warning(
                f"Observation queue full, dropped {observation.observation_id}"
            )
    
    def observe_event(
        self,
        kind: ObservationKind,
        subject: str,
        event: str,
        inputs: Optional[Dict[str, Any]] = None,
        outputs: Optional[Dict[str, Any]] = None,
        state_before: Optional[Dict[str, Any]] = None,
        state_after: Optional[Dict[str, Any]] = None,
        duration_ns: Optional[int] = None,
        call_stack: Optional[List[str]] = None,
        trace_id: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
    ) -> Observation:
        """
        Record an observation (used by hooks or manual instrumentation).
        
        Args:
            kind: Type of observation
            subject: What is being observed
            event: What happened
            inputs: Input parameters
            outputs: Output values
            state_before: State before event
            state_after: State after event
            duration_ns: Duration in nanoseconds
            call_stack: Call stack
            trace_id: Distributed trace ID
            tags: Metadata tags
            
        Returns:
            Created observation
        """
        from nakshatra.observer.observation import make_observation
        
        # Create observation
        observation = make_observation(
            kind=kind,
            subject=subject,
            event=event,
            producer_id=self.config.producer_id,
            inputs=inputs,
            outputs=outputs,
            state_before=state_before,
            state_after=state_after,
            duration_ns=duration_ns,
            call_stack=call_stack,
            trace_id=trace_id,
            tags=tags,
        )
        
        # Sanitize
        obs_dict = observation.to_dict()
        sanitized_dict = self.sanitizer.sanitize(obs_dict)
        
        # Recreate observation with sanitized data
        observation = Observation.from_dict(sanitized_dict)
        
        # Emit
        self.emit(observation)
        
        return observation
    
    def flush(self, timeout: float = 5.0):
        """
        Flush pending observations.
        
        Args:
            timeout: Max time to wait for flush
        """
        logger.info("Flushing watcher...")
        
        # Wait for queue to empty
        start = datetime.now(timezone.utc)
        while not self._queue.empty():
            if (datetime.now(timezone.utc) - start).total_seconds() > timeout:
                logger.warning(f"Flush timeout after {timeout}s")
                break
            threading.Event().wait(0.1)
        
        logger.info("Watcher flushed")
    
    def shutdown(self, timeout: float = 10.0):
        """
        Shutdown watcher cleanly.
        
        Args:
            timeout: Max time to wait for shutdown
        """
        logger.info("Shutting down watcher...")
        
        # Stop worker
        self._stop_event.set()
        
        # Wait for worker to finish
        if self._worker_thread:
            self._worker_thread.join(timeout=timeout)
        
        # Final flush
        self.flush(timeout=timeout/2)
        
        # Close WAL
        self.wal.close()
        
        logger.info("Watcher shut down")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get watcher statistics."""
        with self._stats_lock:
            stats = self._stats.copy()
        
        stats.update({
            "queue_size": self._queue.qsize(),
            "queue_max": self.config.queue_size,
            "sanitizer_stats": self.sanitizer.get_stats(),
            "wal_stats": self.wal.get_stats(),
        })
        
        return stats


# Global watcher instance (singleton pattern)
_global_watcher: Optional[Watcher] = None
_watcher_lock = threading.Lock()


def get_global_watcher() -> Optional[Watcher]:
    """Get global watcher instance."""
    return _global_watcher


def init_global_watcher(
    config: WatcherConfig,
    sanitizer: Sanitizer,
    wal: WriteAheadLog,
    memory_writer: Optional['ObservationWriter'] = None,
) -> Watcher:
    """
    Initialize global watcher.
    
    Args:
        config: Watcher configuration
        sanitizer: Sanitizer instance
        wal: Write-ahead log
        memory_writer: Optional memory writer
        
    Returns:
        Watcher instance
    """
    global _global_watcher
    
    with _watcher_lock:
        if _global_watcher is not None:
            logger.warning("Global watcher already initialized")
            return _global_watcher
        
        _global_watcher = Watcher(
            config=config,
            sanitizer=sanitizer,
            wal=wal,
            memory_writer=memory_writer,
        )
        
        return _global_watcher
