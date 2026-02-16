"""
Execution Trace Module
======================
Immutable, per-run execution records for auditability.

- ExecutionTrace: captures input, policy decisions, memory diff, outcome
- Persisted via TemporalLedger
- Every commit has a permanent explanation
"""

from nakshatra.trace.execution_trace import ExecutionTrace, TraceEntry

__all__ = ['ExecutionTrace', 'TraceEntry']
