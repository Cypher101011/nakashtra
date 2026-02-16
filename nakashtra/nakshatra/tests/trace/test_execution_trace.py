"""
Tests for ExecutionTrace
========================
Operational Level-7.5: Auditability & Explanation

Tests verify:
- Immutable trace entries
- Policy decisions are recorded
- Traces are sealable (frozen)
- Complete decision chain is captured
- JSON serialization for persistence
"""

import pytest
import json
from datetime import datetime

from nakshatra.trace.execution_trace import (
    ExecutionTrace,
    ExecutionTraceStore,
    TraceEntry,
    PolicyDecision,
    DecisionType,
)


class TestTraceEntryImmutability:
    """TraceEntry objects are immutable."""

    def test_trace_entry_is_frozen(self):
        entry = TraceEntry(
            timestamp="2024-01-01T00:00:00",
            phase="PRE_CHECK",
            operation="Policy check",
            memory_snapshot_hash="abc123",
            policy_decision=None,
            exception=None,
        )
        # Try to mutate
        with pytest.raises(Exception):  # frozen dataclass
            entry.phase = "EXECUTING"

    def test_trace_entry_serialization(self):
        entry = TraceEntry(
            timestamp="2024-01-01T00:00:00",
            phase="PRE_CHECK",
            operation="Check passed",
            memory_snapshot_hash=None,
            policy_decision=None,
            exception=None,
        )
        d = entry.to_dict()
        assert d["phase"] == "PRE_CHECK"
        assert d["operation"] == "Check passed"


class TestExecutionTraceCreation:
    """ExecutionTrace creation and basic operations."""

    def test_create_trace(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        assert trace.run_id == "run-0000000001"
        assert trace.input_payload_hash == "hash123"
        assert len(trace.trace_entries) == 0
        assert not trace.is_sealed()

    def test_append_entry(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        entry = trace.append_entry(
            phase="PRE_CHECK",
            operation="Checking policy",
        )
        assert entry.phase == "PRE_CHECK"
        assert len(trace.trace_entries) == 1

    def test_append_multiple_entries(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        for i in range(3):
            trace.append_entry(
                phase="EXECUTING",
                operation=f"Operation {i}",
            )
        assert len(trace.trace_entries) == 3


class TestTraceSealing:
    """Sealing traces makes them immutable."""

    def test_seal_trace(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace.append_entry(
            phase="PRE_CHECK",
            operation="Check passed",
        )
        
        assert not trace.is_sealed()
        trace.seal("APPROVED")
        assert trace.is_sealed()
        assert trace.final_outcome == "APPROVED"
        assert trace.sealed_timestamp is not None

    def test_cannot_append_after_seal(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace.seal("APPROVED")
        
        # Try to append after seal
        with pytest.raises(RuntimeError):
            trace.append_entry(
                phase="POST_COMMIT",
                operation="Should fail",
            )

    def test_seal_returns_hash(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace.append_entry(
            phase="PRE_CHECK",
            operation="Check",
        )
        
        trace_hash = trace.seal("APPROVED")
        assert trace_hash is not None
        assert len(trace_hash) == 64  # SHA256 hex

    def test_seal_idempotent(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        hash1 = trace.seal("APPROVED")
        hash2 = trace.seal("APPROVED")
        assert hash1 == hash2


class TestPolicyDecisions:
    """Recording policy decisions in traces."""

    def test_add_policy_decision(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        decision = PolicyDecision(
            decision_type="PRE_CHECK",
            timestamp="2024-01-01T00:00:00",
            rule_id="rule-123",
            verdict="APPROVED",
            reason=None,
            context_hash="ctx123",
        )
        entry = trace.append_entry(
            phase="PRE_CHECK",
            operation="Policy evaluation",
            policy_decision=decision,
        )
        assert entry.policy_decision is not None
        assert entry.policy_decision.verdict == "APPROVED"

    def test_policy_decisions_summary(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        
        # Add decisions with different verdicts
        for verdict in ["APPROVED", "APPROVED", "DENIED"]:
            decision = PolicyDecision(
                decision_type="PRE_CHECK",
                timestamp="2024-01-01T00:00:00",
                rule_id="rule-123",
                verdict=verdict,
                reason=None,
                context_hash="",
            )
            trace.append_entry(
                phase="PRE_CHECK",
                operation=f"Decision: {verdict}",
                policy_decision=decision,
            )
        
        summary = trace.policy_decisions_summary()
        assert summary["APPROVED"] == 2
        assert summary["DENIED"] == 1

    def test_exception_summary(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace.append_entry(
            phase="EXECUTING",
            operation="Normal operation",
        )
        trace.append_entry(
            phase="ERROR",
            operation="Error happened",
            exception="ValueError: invalid input",
        )
        
        exc = trace.exception_summary()
        assert exc == "ValueError: invalid input"


class TestTraceIntegrity:
    """Verify trace integrity after sealing."""

    def test_verify_integrity_unsealed(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        # Unsealed trace cannot be verified
        assert not trace.verify_integrity()

    def test_verify_integrity_sealed(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace.append_entry(phase="PRE_CHECK", operation="Check")
        trace.seal("APPROVED")
        
        # Sealed trace should pass verification
        assert trace.verify_integrity()

    def test_compute_hash_deterministic(self):
        # Create two identical traces
        trace1 = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace1.append_entry(phase="PRE_CHECK", operation="Check")
        trace1.seal("APPROVED")
        
        trace2 = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace2.append_entry(phase="PRE_CHECK", operation="Check")
        trace2.seal("APPROVED")
        
        # Hashes should match
        assert trace1.compute_hash() == trace2.compute_hash()


class TestTraceSerialization:
    """JSON export/import for persistence."""

    def test_to_dict(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace.append_entry(phase="PRE_CHECK", operation="Check")
        trace.seal("APPROVED")
        
        d = trace.to_dict()
        assert d["run_id"] == "run-0000000001"
        assert d["final_outcome"] == "APPROVED"
        assert len(d["entries"]) == 1

    def test_to_json(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        trace.append_entry(phase="PRE_CHECK", operation="Check")
        trace.seal("APPROVED")
        
        json_str = trace.to_json()
        data = json.loads(json_str)
        assert data["run_id"] == "run-0000000001"
        assert data["final_outcome"] == "APPROVED"


class TestExecutionTraceStore:
    """Trace storage and retrieval."""

    def test_create_trace(self):
        store = ExecutionTraceStore()
        trace = store.create_trace("run-0000000001", "hash123")
        assert trace.run_id == "run-0000000001"

    def test_get_trace(self):
        store = ExecutionTraceStore()
        store.create_trace("run-0000000001", "hash123")
        trace = store.get_trace("run-0000000001")
        assert trace is not None
        assert trace.run_id == "run-0000000001"

    def test_get_nonexistent_trace(self):
        store = ExecutionTraceStore()
        trace = store.get_trace("nonexistent")
        assert trace is None

    def test_seal_trace(self):
        store = ExecutionTraceStore()
        trace = store.create_trace("run-0000000001", "hash123")
        trace.append_entry(phase="PRE_CHECK", operation="Check")
        
        trace_hash = store.seal_trace("run-0000000001", "APPROVED")
        assert trace_hash is not None

    def test_get_sealed_traces(self):
        store = ExecutionTraceStore()
        
        # Create and seal 2 traces
        trace1 = store.create_trace("run-0000000001", "hash1")
        trace1.append_entry(phase="PRE_CHECK", operation="Check")
        store.seal_trace("run-0000000001", "APPROVED")
        
        trace2 = store.create_trace("run-0000000002", "hash2")
        trace2.append_entry(phase="PRE_CHECK", operation="Check")
        store.seal_trace("run-0000000002", "DENIED")
        
        # Create but don't seal 1 trace
        trace3 = store.create_trace("run-0000000003", "hash3")
        
        sealed = store.get_sealed_traces()
        assert len(sealed) == 2

    def test_export_all_traces(self):
        store = ExecutionTraceStore()
        
        for i in range(3):
            trace = store.create_trace(f"run-{i:010d}", f"hash{i}")
            trace.append_entry(phase="PRE_CHECK", operation=f"Check {i}")
        
        json_str = store.export_all_traces()
        data = json.loads(json_str)
        assert data["version"] == "1.0"
        assert len(data["traces"]) == 3

    def test_duplicate_trace_returns_existing(self):
        store = ExecutionTraceStore()
        trace1 = store.create_trace("run-0000000001", "hash123")
        trace1.append_entry(phase="PRE_CHECK", operation="Check")
        
        # Try to create again
        trace2 = store.create_trace("run-0000000001", "hash123")
        
        # Should return existing
        assert trace1 is trace2


class TestTraceDecisionChain:
    """Complete decision chain captured in trace."""

    def test_pre_post_decision_chain(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        
        # PRE_CHECK decision
        pre_decision = PolicyDecision(
            decision_type="PRE_CHECK",
            timestamp="2024-01-01T00:00:00",
            rule_id="rule-1",
            verdict="APPROVED",
            reason=None,
            context_hash="ctx1",
        )
        trace.append_entry(
            phase="PRE_CHECK",
            operation="Pre-check approved",
            policy_decision=pre_decision,
        )
        
        # EXECUTING phase
        trace.append_entry(
            phase="EXECUTING",
            operation="Executing logic",
        )
        
        # POST_COMMIT decision
        post_decision = PolicyDecision(
            decision_type="POST_COMMIT",
            timestamp="2024-01-01T00:00:01",
            rule_id="rule-2",
            verdict="APPROVED",
            reason=None,
            context_hash="ctx2",
        )
        trace.append_entry(
            phase="POST_COMMIT",
            operation="Post-commit approved",
            policy_decision=post_decision,
        )
        
        trace.seal("APPROVED")
        
        # Verify full chain is present
        entries = trace.get_entries()
        assert len(entries) == 3
        assert entries[0].policy_decision.decision_type == "PRE_CHECK"
        assert entries[2].policy_decision.decision_type == "POST_COMMIT"

    def test_failed_execution_chain(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        
        # PRE_CHECK fails
        decision = PolicyDecision(
            decision_type="PRE_CHECK",
            timestamp="2024-01-01T00:00:00",
            rule_id="rule-1",
            verdict="DENIED",
            reason="Insufficient permissions",
            context_hash="ctx1",
        )
        trace.append_entry(
            phase="PRE_CHECK",
            operation="Pre-check denied",
            policy_decision=decision,
        )
        
        trace.seal("DENIED")
        
        summary = trace.policy_decisions_summary()
        assert summary["DENIED"] == 1

    def test_error_in_execution(self):
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        
        trace.append_entry(phase="PRE_CHECK", operation="Check passed")
        trace.append_entry(phase="EXECUTING", operation="Logic running")
        trace.append_entry(
            phase="ERROR",
            operation="Execution failed",
            exception="RuntimeError: Out of memory",
        )
        
        trace.seal("ERROR")
        
        exc = trace.exception_summary()
        assert "Out of memory" in exc
