"""
Observation Writer
==================

Bounded queue + background flush + circuit breaker.
Ensures observations reach committed memory with backpressure handling.
"""

import queue
import threading
import logging
import time
from typing import Optional, Callable
from dataclasses import dataclass
from enum import Enum

from nakshatra.observer.observation import Observation
from nakshatra.observer.wal import WriteAheadLog

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject writes
    HALF_OPEN = "half_open"  # Testing recovery


@dataclass
class WriterStats:
    """Writer statistics."""
    writes_attempted: int = 0
    writes_succeeded: int = 0
    writes_failed: int = 0
    writes_dropped: int = 0
    queue_full_count: int = 0
    circuit_breaks: int = 0


class CircuitBreaker:
    """
    Circuit breaker for write failures.
    
    Prevents cascading failures by opening circuit
    after threshold failures.
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        reset_timeout: float = 60.0,
    ):
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = 0.0
        self._lock = threading.Lock()
    
    def record_success(self):
        """Record successful write."""
        with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                # Recovery successful
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                logger.info("Circuit breaker closed (recovered)")
    
    def record_failure(self):
        """Record failed write."""
        with self._lock:
            self.failure_count += 1
            self.last_failure_time = time.time()
            
            if self.failure_count >= self.failure_threshold:
                if self.state == CircuitState.CLOSED:
                    self.state = CircuitState.OPEN
                    logger.error(
                        f"Circuit breaker opened after {self.failure_count} failures"
                    )
    
    def should_allow_write(self) -> bool:
        """Check if write should be allowed."""
        with self._lock:
            if self.state == CircuitState.CLOSED:
                return True
            
            if self.state == CircuitState.OPEN:
                # Check if timeout elapsed
                if time.time() - self.last_failure_time > self.reset_timeout:
                    self.state = CircuitState.HALF_OPEN
                    logger.info("Circuit breaker half-open (testing)")
                    return True
                return False
            
            # HALF_OPEN state
            return True


class ObservationWriter:
    """
    Durable observation writer with backpressure.
    
    Features:
    - Bounded queue for async writes
    - Background worker thread
    - Circuit breaker for failures
    - WAL fallback
    - Backpressure metrics
    """
    
    def __init__(
        self,
        wal: WriteAheadLog,
        memory_writer: Optional[Callable] = None,
        queue_size: int = 10000,
        batch_size: int = 100,
        flush_interval: float = 1.0,
    ):
        self.wal = wal
        self.memory_writer = memory_writer
        self.queue_size = queue_size
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        
        # Queue
        self._queue: queue.Queue = queue.Queue(maxsize=queue_size)
        
        # Worker
        self._worker: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # Circuit breaker
        self._circuit_breaker = CircuitBreaker()
        
        # Stats
        self._stats = WriterStats()
        self._stats_lock = threading.Lock()
        
        # Start worker
        self._start_worker()
        
        logger.info(
            f"ObservationWriter initialized: "
            f"queue_size={queue_size}, batch_size={batch_size}"
        )
    
    def _start_worker(self):
        """Start background worker."""
        self._worker = threading.Thread(
            target=self._worker_loop,
            name="observation-writer",
            daemon=True,
        )
        self._worker.start()
    
    def _worker_loop(self):
        """Background worker loop."""
        batch = []
        last_flush = time.time()
        
        while not self._stop_event.is_set():
            try:
                # Get from queue with timeout
                try:
                    obs = self._queue.get(timeout=0.1)
                    batch.append(obs)
                except queue.Empty:
                    pass
                
                # Flush if batch full or time elapsed
                now = time.time()
                should_flush = (
                    len(batch) >= self.batch_size or
                    (batch and (now - last_flush) >= self.flush_interval)
                )
                
                if should_flush:
                    self._flush_batch(batch)
                    batch = []
                    last_flush = now
                    
            except Exception as e:
                logger.exception(f"Error in writer worker: {e}")
        
        # Final flush
        if batch:
            self._flush_batch(batch)
        
        logger.info("Writer worker stopped")
    
    def _flush_batch(self, batch: list[Observation]):
        """
        Flush batch of observations.
        
        Args:
            batch: Observations to flush
        """
        for obs in batch:
            self._write_one(obs)
    
    def _write_one(self, obs: Observation):
        """
        Write single observation.
        
        Args:
            obs: Observation to write
        """
        with self._stats_lock:
            self._stats.writes_attempted += 1
        
        try:
            # Always write to WAL first (durable)
            self.wal.append(obs)
            
            # Try to write to memory if available
            if self.memory_writer and self._circuit_breaker.should_allow_write():
                try:
                    from nakshatra.adapters.observer_adapter import ObservationWriter
                    
                    # Assume memory_writer is ObservationWriter instance
                    success = self.memory_writer.write_committed(obs)
                    
                    if success:
                        self._circuit_breaker.record_success()
                        with self._stats_lock:
                            self._stats.writes_succeeded += 1
                    else:
                        # Duplicate - still success
                        with self._stats_lock:
                            self._stats.writes_succeeded += 1
                        
                except Exception as e:
                    logger.error(f"Failed to write to memory: {e}")
                    self._circuit_breaker.record_failure()
                    
                    with self._stats_lock:
                        self._stats.writes_failed += 1
            else:
                # Circuit open or no memory writer
                # WAL write succeeded, that's enough
                with self._stats_lock:
                    self._stats.writes_succeeded += 1
                    
        except Exception as e:
            logger.error(f"Failed to write observation: {e}")
            
            with self._stats_lock:
                self._stats.writes_failed += 1
    
    def write(self, observation: Observation) -> bool:
        """
        Write observation asynchronously.
        
        Args:
            observation: Observation to write
            
        Returns:
            True if enqueued, False if dropped
        """
        try:
            self._queue.put_nowait(observation)
            return True
        except queue.Full:
            # Queue full - drop with warning
            with self._stats_lock:
                self._stats.writes_dropped += 1
                self._stats.queue_full_count += 1
            
            logger.warning(
                f"Writer queue full, dropped observation {observation.observation_id}"
            )
            return False
    
    def flush(self, timeout: float = 5.0):
        """
        Flush pending writes.
        
        Args:
            timeout: Max time to wait
        """
        start = time.time()
        
        while not self._queue.empty():
            if time.time() - start > timeout:
                logger.warning(f"Flush timeout after {timeout}s")
                break
            time.sleep(0.1)
    
    def shutdown(self, timeout: float = 10.0):
        """
        Shutdown writer cleanly.
        
        Args:
            timeout: Max time to wait
        """
        logger.info("Shutting down writer...")
        
        # Stop worker
        self._stop_event.set()
        
        # Wait for worker
        if self._worker:
            self._worker.join(timeout=timeout)
        
        logger.info("Writer shut down")
    
    def get_stats(self) -> dict:
        """Get writer statistics."""
        with self._stats_lock:
            return {
                "writes_attempted": self._stats.writes_attempted,
                "writes_succeeded": self._stats.writes_succeeded,
                "writes_failed": self._stats.writes_failed,
                "writes_dropped": self._stats.writes_dropped,
                "queue_full_count": self._stats.queue_full_count,
                "queue_size": self._queue.qsize(),
                "queue_max": self.queue_size,
                "circuit_state": self._circuit_breaker.state.value,
            }
    
    def is_healthy(self) -> bool:
        """Check if writer is healthy."""
        stats = self.get_stats()
        
        # Check queue backlog
        if stats["queue_size"] > self.queue_size * 0.8:
            return False
        
        # Check circuit breaker
        if self._circuit_breaker.state == CircuitState.OPEN:
            return False
        
        return True
