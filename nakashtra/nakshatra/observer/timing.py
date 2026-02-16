"""
Timing Utilities
================

Monotonic timestamp utilities for deterministic ordering.
Provides high-resolution timing for observations.
"""

import time
from datetime import datetime, timezone
from typing import Tuple
from dataclasses import dataclass


@dataclass
class Timestamp:
    """
    Complete timestamp with both wall-clock and monotonic time.
    
    Wall-clock (UTC) for human readability.
    Monotonic (ns) for deterministic ordering.
    """
    utc: str  # ISO 8601 format
    monotonic_ns: int  # Nanoseconds since arbitrary epoch
    
    @classmethod
    def now(cls) -> 'Timestamp':
        """Capture current timestamp."""
        return cls(
            utc=datetime.now(timezone.utc).isoformat(),
            monotonic_ns=time.monotonic_ns(),
        )
    
    def to_dict(self):
        """Convert to dictionary."""
        return {
            "timestamp_utc": self.utc,
            "monotonic_ns": self.monotonic_ns,
        }


def get_monotonic_ns() -> int:
    """
    Get current monotonic time in nanoseconds.
    
    Monotonic time is guaranteed to never go backwards,
    making it suitable for ordering events even across
    system clock adjustments.
    
    Returns:
        Nanoseconds since arbitrary epoch
    """
    return time.monotonic_ns()


def get_utc_iso() -> str:
    """
    Get current UTC time in ISO 8601 format.
    
    Returns:
        ISO 8601 timestamp string
    """
    return datetime.now(timezone.utc).isoformat()


def get_timestamp() -> Tuple[str, int]:
    """
    Get both UTC and monotonic timestamps.
    
    Returns:
        Tuple of (utc_iso, monotonic_ns)
    """
    return (get_utc_iso(), get_monotonic_ns())


def duration_ns(start_monotonic: int, end_monotonic: int) -> int:
    """
    Calculate duration in nanoseconds.
    
    Args:
        start_monotonic: Start time (monotonic ns)
        end_monotonic: End time (monotonic ns)
        
    Returns:
        Duration in nanoseconds
    """
    return end_monotonic - start_monotonic


def duration_ms(start_monotonic: int, end_monotonic: int) -> float:
    """
    Calculate duration in milliseconds.
    
    Args:
        start_monotonic: Start time (monotonic ns)
        end_monotonic: End time (monotonic ns)
        
    Returns:
        Duration in milliseconds
    """
    return duration_ns(start_monotonic, end_monotonic) / 1_000_000


class Timer:
    """
    Simple context manager timer using monotonic time.
    
    Usage:
        with Timer() as t:
            do_work()
        print(f"Took {t.duration_ms}ms")
    """
    
    def __init__(self):
        self.start_ns: int = 0
        self.end_ns: int = 0
        self.duration_ns: int = 0
        
    def __enter__(self):
        self.start_ns = get_monotonic_ns()
        return self
    
    def __exit__(self, *args):
        self.end_ns = get_monotonic_ns()
        self.duration_ns = self.end_ns - self.start_ns
    
    @property
    def duration_ms(self) -> float:
        """Duration in milliseconds."""
        return self.duration_ns / 1_000_000
    
    @property
    def duration_us(self) -> float:
        """Duration in microseconds."""
        return self.duration_ns / 1_000


def sequence_number() -> int:
    """
    Generate monotonic sequence number.
    
    Uses monotonic time modulo 1 billion as sequence.
    Wraps every ~1 second but provides ordering within windows.
    
    Returns:
        Sequence number
    """
    return get_monotonic_ns() % (10**9)
