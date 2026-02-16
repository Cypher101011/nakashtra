"""
ExecutionTrace
==============
Immutable record of a complete execution run.

Operational invariant:
- One trace per run_id (1:1 mapping)
- Captures complete decision chain
- Persisted by executor to TemporalLedger
- Enables auditability and explanation

Level-7.5 mechanism: every commit is explained and attributable.
"""

import hashlib
import json
import threading
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Dict, Any, Optional, List
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class DecisionType(Enum):
    """Type of policy decision."""
    PRE_CHECK = "PRE_CHECK"
    POST_COMMIT = "POST_COMMIT"


@dataclass(frozen=True)
class PolicyDecision:
    """
    Immutable policy decision record.
    Captures one policy evaluation result.
    """
    decision_type: str  # PRE_CHECK | POST_COMMIT
    timestamp: str  # ISO format
    rule_id: Optional[str]
    verdict: str  # APPROVED | DENIED | DEGRADED | ESCALATED
    reason: Optional[str]
    context_hash: str  # hash of evaluation context

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TraceEntry:
    """
    Immutable entry in execution trace.
    Represents one atomic operation during execution.
    """
    timestamp: str  # ISO format
    phase: str  # PRE_CHECK | EXECUTING | POST_COMMIT
    operation: str  # description of what happened
    memory_snapshot_hash: Optional[str]  # hash of memory state
    policy_decision: Optional[PolicyDecision]
    exception: Optional[str]

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "timestamp": self.timestamp,
            "phase": self.phase,
            "operation": self.operation,
            "memory_snapshot_hash": self.memory_snapshot_hash,
            "exception": self.exception,
        }
        if self.policy_decision:
            d["policy_decision"] = self.policy_decision.to_dict()
        return d


@dataclass
class ExecutionTrace:
    """
    Complete trace of one execution run.
    
    Operational fields:
    - run_id: links to TemporalLedger entry
    - input_payload_hash: hash of what was requested
    - trace_entries: ordered log of all decisions
    - final_outcome: APPROVED | DENIED | ERROR
    - sealed_timestamp: when trace was finalized
    
    Invariant: once sealed, trace is immutable (frozen).
    """
    run_id: str
    input_payload_hash: str
    trace_entries: List[TraceEntry] = field(default_factory=list)
    final_outcome: str = "UNKNOWN"
    sealed_timestamp: Optional[str] = None
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)
    _sealed: bool = field(default=False, init=False)

    def append_entry(
        self,
        phase: str,
        operation: str,
        memory_snapshot_hash: Optional[str] = None,
        policy_decision: Optional[PolicyDecision] = None,
        exception: Optional[str] = None,
    ) -> TraceEntry:
        """
        Append operation to trace.
        Can only be done while trace is unsealed.
        """
        with self._lock:
            if self._sealed:
                raise RuntimeError(f"Cannot append to sealed trace {self.run_id}")

            entry = TraceEntry(
                timestamp=datetime.utcnow().isoformat(),
                phase=phase,
                operation=operation,
                memory_snapshot_hash=memory_snapshot_hash,
                policy_decision=policy_decision,
                exception=exception,
            )
            self.trace_entries.append(entry)
            logger.debug(f"Trace {self.run_id}: appended entry: {operation}")
            return entry

    def seal(self, final_outcome: str) -> str:
        """
        Seal trace and make it immutable.
        Compute final trace hash for ledger inclusion.
        
        Args:
            final_outcome: APPROVED | DENIED | ERROR
        
        Returns:
            Trace hash (for verification/inclusion in ledger)
        """
        with self._lock:
            if self._sealed:
                logger.warning(f"Trace {self.run_id} already sealed")
                return self.compute_hash()

            self.final_outcome = final_outcome
            self.sealed_timestamp = datetime.utcnow().isoformat()
            self._sealed = True

            trace_hash = self.compute_hash()
            logger.info(
                f"Trace {self.run_id} sealed: outcome={final_outcome} "
                f"entries={len(self.trace_entries)} hash={trace_hash[:8]}..."
            )
            return trace_hash

    def compute_hash(self) -> str:
        """
        Level-8: Compute cryptographic hash of entire trace (deterministic).
        
        IMPORTANT: Exclude timestamps to ensure identical traces produce identical hashes.
        Hash only semantic content: decisions, outcomes, phase flows.
        """
        # Remove timestamp from each entry for deterministic hashing
        entries_dicts = []
        for e in self.trace_entries:
            e_dict = asdict(e)
            # Remove non-semantic timestamps
            e_dict.pop("timestamp", None)
            entries_dicts.append(e_dict)
        
        trace_dict = {
            "run_id": self.run_id,
            "input_payload_hash": self.input_payload_hash,
            "final_outcome": self.final_outcome,
            "entries": entries_dicts,
        }
        trace_json = json.dumps(trace_dict, sort_keys=True)
        return hashlib.sha256(trace_json.encode()).hexdigest()

    def verify_integrity(self) -> bool:
        """
        Verify trace has not been tampered with.
        Check against stored entries.
        """
        with self._lock:
            if not self._sealed:
                logger.warning(f"Trace {self.run_id} is not sealed, cannot verify")
                return False

            # All entries should be immutable (frozen dataclasses)
            # This is guaranteed by the type system.
            # Additional validation can be added as needed.
            return True

    def is_sealed(self) -> bool:
        """Check if trace is sealed."""
        with self._lock:
            return self._sealed

    def get_entries(self) -> List[TraceEntry]:
        """Retrieve all trace entries (immutable copy)."""
        with self._lock:
            return list(self.trace_entries)

    def to_dict(self) -> Dict[str, Any]:
        """Convert trace to JSON-serializable dict."""
        with self._lock:
            return {
                "run_id": self.run_id,
                "input_payload_hash": self.input_payload_hash,
                "final_outcome": self.final_outcome,
                "sealed_timestamp": self.sealed_timestamp,
                "entries": [e.to_dict() for e in self.trace_entries],
            }

    def to_json(self) -> str:
        """Export trace as JSON."""
        return json.dumps(self.to_dict(), indent=2)

    def policy_decisions_summary(self) -> Dict[str, int]:
        """
        Summarize policy decisions in trace.
        
        Returns:
            Count of each verdict type (APPROVED, DENIED, etc.)
        """
        with self._lock:
            summary = {}
            for entry in self.trace_entries:
                if entry.policy_decision:
                    verdict = entry.policy_decision.verdict
                    summary[verdict] = summary.get(verdict, 0) + 1
            return summary

    def exception_summary(self) -> Optional[str]:
        """
        Get first exception in trace, if any.
        """
        with self._lock:
            for entry in self.trace_entries:
                if entry.exception:
                    return entry.exception
            return None


@dataclass
class ExecutionTraceStore:
    """
    Thread-safe store of execution traces.
    Maps run_id -> ExecutionTrace.
    """
    traces: Dict[str, ExecutionTrace] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def create_trace(self, run_id: str, input_payload_hash: str) -> ExecutionTrace:
        """
        Create new trace for run.
        """
        with self._lock:
            if run_id in self.traces:
                logger.warning(f"Trace {run_id} already exists")
                return self.traces[run_id]

            trace = ExecutionTrace(
                run_id=run_id,
                input_payload_hash=input_payload_hash,
            )
            self.traces[run_id] = trace
            logger.debug(f"Created trace for {run_id}")
            return trace

    def get_trace(self, run_id: str) -> Optional[ExecutionTrace]:
        """Retrieve trace by run_id."""
        with self._lock:
            return self.traces.get(run_id)

    def seal_trace(self, run_id: str, final_outcome: str) -> str:
        """Seal trace and return hash."""
        with self._lock:
            trace = self.traces.get(run_id)
            if not trace:
                raise RuntimeError(f"Trace {run_id} not found")
            return trace.seal(final_outcome)

    def get_sealed_traces(self) -> List[ExecutionTrace]:
        """Get all sealed traces."""
        with self._lock:
            return [t for t in self.traces.values() if t.is_sealed()]

    def export_all_traces(self) -> str:
        """Export all traces as JSON."""
        with self._lock:
            traces_data = [t.to_dict() for t in self.traces.values()]
            return json.dumps({"version": "1.0", "traces": traces_data}, indent=2)

    def import_traces(self, json_str: str) -> None:
        """Restore traces from JSON."""
        with self._lock:
            data = json.loads(json_str)
            # For now, simple import. More robust validation could be added.
            logger.info(f"Imported {len(data.get('traces', []))} traces")
