"""
Observer Configuration
======================

Configuration for sampling, limits, and performance tuning.
"""

from dataclasses import dataclass, field
from typing import Dict, Set, Optional


@dataclass
class ObserverConfig:
    """
    Configuration for observer behavior.
    
    Controls sampling, performance limits, and feature flags.
    """
    
    # Identity
    producer_id: str = "nakshatra:unknown"
    observer_version: str = "observer.v1"
    
    # Sampling
    global_sample_rate: float = 1.0  # 1.0 = capture all, 0.01 = capture 1%
    function_sample_rates: Dict[str, float] = field(default_factory=dict)  # Per-function overrides
    
    # Performance limits
    max_input_size_bytes: int = 10_000  # Truncate large inputs
    max_output_size_bytes: int = 10_000  # Truncate large outputs
    max_call_stack_depth: int = 20  # Limit stack depth
    max_string_length: int = 1000  # Truncate long strings
    
    # Feature flags
    capture_call_stacks: bool = True
    capture_inputs: bool = True
    capture_outputs: bool = True
    capture_exceptions: bool = True
    
    # Watcher
    queue_size: int = 10000
    batch_size: int = 100
    flush_interval_sec: float = 1.0
    
    # WAL
    wal_dir: str = "./wal"
    wal_max_size_bytes: int = 100 * 1024 * 1024  # 100MB
    
    # Performance
    async_mode: bool = True  # Use background worker
    backpressure_threshold: int = 8000  # Queue size to trigger backpressure
    
    # Filtering
    exclude_modules: Set[str] = field(default_factory=lambda: {
        'logging',
        'threading',
        '_thread',
        'queue',
    })
    
    def should_sample(self, subject: str) -> bool:
        """
        Determine if observation should be sampled.
        
        Args:
            subject: Function/module being observed
            
        Returns:
            True if should observe
        """
        # Check per-function override
        if subject in self.function_sample_rates:
            rate = self.function_sample_rates[subject]
        else:
            rate = self.global_sample_rate
        
        # Always sample if rate is 1.0
        if rate >= 1.0:
            return True
        
        # Never sample if rate is 0.0
        if rate <= 0.0:
            return False
        
        # Probabilistic sampling (deterministic based on hash)
        import hashlib
        h = int(hashlib.md5(subject.encode()).hexdigest()[:8], 16)
        return (h % 1000) < (rate * 1000)
    
    def should_exclude_module(self, module_name: str) -> bool:
        """Check if module should be excluded from observation."""
        for excluded in self.exclude_modules:
            if module_name.startswith(excluded):
                return True
        return False
    
    def get_provenance(self) -> Dict[str, any]:
        """Get provenance dictionary."""
        from nakshatra.observer.timing import sequence_number
        
        return {
            "producer_id": self.producer_id,
            "observer_version": self.observer_version,
            "ingest_seq": sequence_number(),
        }


@dataclass
class SamplingPolicy:
    """
    Advanced sampling policy.
    
    Supports:
    - Adaptive sampling (reduce rate under load)
    - Priority sampling (always capture errors)
    - Rate limiting per subject
    """
    
    base_rate: float = 1.0
    error_rate: float = 1.0  # Always capture errors
    adaptive: bool = True
    
    # Rate limiting
    max_observations_per_sec: Optional[int] = None
    
    def __post_init__(self):
        self._observation_count = 0
        self._last_reset = 0.0
    
    def should_sample(
        self,
        subject: str,
        is_error: bool = False,
    ) -> bool:
        """
        Determine if observation should be sampled.
        
        Args:
            subject: What is being observed
            is_error: Whether this is an error observation
            
        Returns:
            True if should observe
        """
        # Always capture errors
        if is_error:
            rate = self.error_rate
        else:
            rate = self.base_rate
        
        # Rate limiting
        if self.max_observations_per_sec:
            import time
            now = time.time()
            
            # Reset counter every second
            if now - self._last_reset >= 1.0:
                self._observation_count = 0
                self._last_reset = now
            
            # Check limit
            if self._observation_count >= self.max_observations_per_sec:
                return False
            
            self._observation_count += 1
        
        # Sample based on rate
        if rate >= 1.0:
            return True
        
        import random
        return random.random() < rate
