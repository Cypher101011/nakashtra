"""
Observer Package
================

Omniscient but powerless observation of system behavior.

The observer records everything but understands nothing.
No inference, no reasoning, no classification - just facts.
"""

from nakshatra.observer.observation import (
    Observation,
    ObservationKind,
    Provenance,
    make_observation,
    canonicalize,
    compute_observation_id,
)

from nakshatra.observer.sanitizer import (
    Sanitizer,
    SanitizationConfig,
    RedactionRule,
    create_default_sanitizer,
)

from nakshatra.observer.wal import (
    WriteAheadLog,
    WALRecovery,
    WALEntry,
)

from nakshatra.observer.watcher import (
    Watcher,
    WatcherConfig,
    get_global_watcher,
    init_global_watcher,
)

from nakshatra.observer.hooks import (
    observe,
    observe_state_change,
    observe_resource_usage,
    observe_custom,
    get_call_stack,
)

__all__ = [
    # Observation
    "Observation",
    "ObservationKind",
    "Provenance",
    "make_observation",
    "canonicalize",
    "compute_observation_id",
    
    # Sanitizer
    "Sanitizer",
    "SanitizationConfig",
    "RedactionRule",
    "create_default_sanitizer",
    
    # WAL
    "WriteAheadLog",
    "WALRecovery",
    "WALEntry",
    
    # Watcher
    "Watcher",
    "WatcherConfig",
    "get_global_watcher",
    "init_global_watcher",
    
    # Hooks
    "observe",
    "observe_state_change",
    "observe_resource_usage",
    "observe_custom",
    "get_call_stack",
]

__version__ = "1.0.0"
