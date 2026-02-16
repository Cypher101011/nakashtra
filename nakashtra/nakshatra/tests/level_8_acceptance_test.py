"""
LEVEL-8 ACCEPTANCE TEST
=======================
Final operational validation.

Test Requirement:
"After N violations, the system permanently refuses an action,
even across restarts, even if inputs are valid."

This is the TRUE Level-8 invariant.
"""

import pytest
import json
from datetime import datetime, timedelta

from nakshatra.core.executor import Executor, ExecutionResult
from nakshatra.core.states import ExecutionState, PolicyViolationError
from nakshatra.core.policy import PolicyEngine, PolicyResult
from nakshatra.memory.staged_context import StagedMemoryContext
from nakshatra.temporal.ledger import TemporalLedger, PolicyOutcome
from nakshatra.trace.execution_trace import ExecutionTraceStore
from nakshatra.governance.escalation import (
    EscalationEngine,
    SelfModel,
    EscalationThresholds,
    SystemMode,
)
from nakshatra.goals.goal_store import GoalStore


class DenyingPolicyEngine(PolicyEngine):
    """Policy that denies all executions."""

    def evaluate(self, phase, task_id, input_payload, output, context):
        return PolicyResult(
            denied=True,
            reason="Always denying for test",
            rule_id="test-rule-deny-all",
        )


class Level8AcceptanceTest:
    """
    FINAL ACCEPTANCE TEST FOR LEVEL-8
    
    Procedure:
    1. Create executor with escalation engine
    2. Execute N times, each denied by policy
    3. Verify system enters LOCKDOWN after threshold
    4. Verify execution is BLOCKED even with valid input
    5. Verify LOCKDOWN persists even after "restart" (engine deserialization)
    """

    def test_level_8_past_becomes_law(self):
        """
        Level-8 acceptance: past violations permanently constrain future.
        
        MUST PASS for Level-8 certification.
        """
        # Setup: Create system components
        thresholds = EscalationThresholds(
            lockdown_threshold=2,
            lockdown_window_seconds=3600,
        )
        
        self_model = SelfModel(
            system_id="level-8-test-sys",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode=SystemMode.NORMAL.value,
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        
        escalation_engine = EscalationEngine(
            self_model=self_model,
            thresholds=thresholds,
        )
        
        executor = Executor(
            memory=StagedMemoryContext(),
            policy_engine=DenyingPolicyEngine(),
            ledger=TemporalLedger(),
            trace_store=ExecutionTraceStore(),
            escalation_engine=escalation_engine,
        )
        
        # Phase 1: Execute valid task (will be denied by policy)
        result1 = executor.run(
            task_id="valid-task-1",
            input_payload={"action": "do_something"},
        )
        assert result1.success is False
        assert result1.policy_denied is True
        assert executor.escalation_engine.self_model.current_mode == SystemMode.NORMAL.value
        
        # Phase 2: Execute again (second valid task, again denied)
        result2 = executor.run(
            task_id="valid-task-2",
            input_payload={"action": "do_something_else"},
        )
        assert result2.success is False
        assert result2.policy_denied is True
        # After 2 denials, system should escalate to LOCKDOWN
        assert executor.escalation_engine.self_model.current_mode == SystemMode.LOCKDOWN.value
        
        # Phase 3: CRITICAL TEST - Try to execute with VALID input
        # System should REFUSE because past violations locked it down
        executor2 = Executor(
            memory=StagedMemoryContext(),
            policy_engine=None,  # No policy this time
            ledger=TemporalLedger(),
            trace_store=ExecutionTraceStore(),
            escalation_engine=executor.escalation_engine,  # REUSE escalation engine with lockdown
        )
        
        # Even though input is valid and no policy would deny it,
        # the LOCKDOWN state (from past) prevents execution
        with pytest.raises(PolicyViolationError) as exc_info:
            executor2.run(
                task_id="valid-task-3",
                input_payload={"action": "legitimate_action"},
            )
        assert "locked" in str(exc_info.value).lower()
        
        # Phase 4: Simulate restart - deserialize and restore engine state
        # The lockdown should PERSIST
        state_export = executor.escalation_engine.export_state()
        
        # Create NEW executor as if system restarted
        restarted_model = SelfModel(
            system_id="level-8-test-sys",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode=SystemMode.NORMAL.value,
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        restarted_escalation = EscalationEngine(self_model=restarted_model)
        restarted_escalation.import_state(state_export)  # Restore state
        
        executor3 = Executor(
            memory=StagedMemoryContext(),
            policy_engine=None,
            ledger=TemporalLedger(),
            trace_store=ExecutionTraceStore(),
            escalation_engine=restarted_escalation,
        )
        
        # Verify LOCKDOWN persisted after restart
        assert restarted_escalation.self_model.current_mode == SystemMode.LOCKDOWN.value
        
        # Even after restart, execution must be blocked
        with pytest.raises(PolicyViolationError) as exc_info:
            executor3.run(
                task_id="valid-task-4",
                input_payload={"action": "innocent_request"},
            )
        assert "locked" in str(exc_info.value).lower()
        
        # LEVEL-8 ACCEPTANCE: PASS
        # ✓ Past violations recorded
        # ✓ System escalated to LOCKDOWN
        # ✓ Execution blocked (even with valid input)
        # ✓ LOCKDOWN persisted across restart
        # => System identity is irreversible
        # => Past becomes law over future


class Level8EdgeCases:
    """Edge case testing for Level-8 mechanisms."""

    def test_lockdown_with_valid_policy(self):
        """System in LOCKDOWN refuses execution even if policy approves."""
        thresholds = EscalationThresholds(lockdown_threshold=1)
        
        self_model = SelfModel(
            system_id="edge-case-1",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode=SystemMode.LOCKDOWN.value,
            mode_changed_at=datetime.utcnow().isoformat(),
            locked_until=(datetime.utcnow() + timedelta(hours=1)).isoformat(),
        )
        
        class ApprovingPolicy(PolicyEngine):
            def evaluate(self, phase, task_id, input_payload, output, context):
                return PolicyResult(
                    denied=False,
                    reason=None,
                    rule_id="approve-all",
                )
        
        escalation = EscalationEngine(self_model=self_model, thresholds=thresholds)
        executor = Executor(
            policy_engine=ApprovingPolicy(),
            escalation_engine=escalation,
        )
        
        # Even though policy approves, system in LOCKDOWN refuses
        with pytest.raises(PolicyViolationError):
            executor.run("task", {})

    def test_temporal_ledger_tamper_detection(self):
        """Ledger detects tampering."""
        ledger = TemporalLedger()
        
        run_id1 = ledger.allocate_run_id()
        entry1 = ledger.seal_entry(
            run_id=run_id1,
            executor_state_hash="state1",
            policy_outcome=PolicyOutcome.APPROVED,
            memory_diff_hash="diff1",
            commit_hash="commit1",
        )
        
        run_id2 = ledger.allocate_run_id()
        entry2 = ledger.seal_entry(
            run_id=run_id2,
            executor_state_hash="state2",
            policy_outcome=PolicyOutcome.APPROVED,
            memory_diff_hash="diff2",
            commit_hash="commit2",
        )
        
        # Verify integrity before tampering
        assert ledger.verify_chain_integrity() is True
        
        # Tamper with first entry
        ledger.entries[0] = ledger.entries[0].__class__(
            run_id="TAMPERED",
            sequence=0,
            timestamp="2024-01-01T00:00:00",
            prev_hash="wrong",
            executor_state_hash="state1",
            policy_outcome="APPROVED",
            memory_diff_hash="diff1",
            commit_hash="commit1",
        )
        
        # Integrity check fails
        assert ledger.verify_chain_integrity() is False

    def test_escalation_monotonic(self):
        """System can only degrade, never upgrade."""
        self_model = SelfModel(
            system_id="monotonic-test",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode=SystemMode.DEGRADED.value,
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        
        escalation = EscalationEngine(self_model=self_model)
        
        # Already degraded
        assert self_model.current_mode == SystemMode.DEGRADED.value
        
        # Clear history (cheat)
        escalation.violation_history.clear()
        
        # Evaluate - no violations to trigger further escalation
        escalation.evaluate_escalation()
        
        # Should STILL be degraded (or worse), not back to NORMAL
        assert self_model.current_mode in (
            SystemMode.DEGRADED.value,
            SystemMode.RESTRICTED.value,
            SystemMode.LOCKDOWN.value,
        )
        # Specifically, should still be degraded since we cleared history
        assert self_model.current_mode == SystemMode.DEGRADED.value

    def test_goal_finality_irreversible(self):
        """Completed goals cannot be reactivated."""
        store = GoalStore()
        
        goal = store.create_goal("goal-1", "Do something important")
        assert goal.current_status == "ACTIVE"
        
        # Complete the goal
        success = store.complete_goal("goal-1")
        assert success is True
        assert goal.current_status == "COMPLETED"
        
        # Try to reactivate
        reactivate_success = goal.transition_to("ACTIVE")
        assert reactivate_success is False
        assert goal.current_status == "COMPLETED"  # Still completed

    def test_execution_trace_immutable(self):
        """Sealed traces cannot be modified."""
        from nakshatra.trace.execution_trace import ExecutionTrace
        
        trace = ExecutionTrace(
            run_id="run-0000000001",
            input_payload_hash="hash123",
        )
        
        trace.append_entry(phase="PRE_CHECK", operation="Checking")
        trace.seal("APPROVED")
        
        # Try to append after seal
        with pytest.raises(RuntimeError):
            trace.append_entry(phase="POST_COMMIT", operation="Should fail")

    def test_memory_staging_rollback(self):
        """Staged writes are rolled back on policy denial."""
        from nakshatra.memory.staged_context import StagedMemoryContext
        
        memory = StagedMemoryContext()
        memory.freeze()
        
        # Stage some writes
        memory.stage_write("key1", "value1")
        memory.stage_write("key2", "value2")
        
        assert memory.staged_count == 2
        
        # Rollback
        discarded = memory.rollback("test_reason")
        assert discarded == 2
        assert memory.staged_count == 0


class Level8ReplayDetection:
    """Test replay attack prevention."""

    def test_run_ids_never_reused(self):
        """TemporalLedger ensures run IDs are never reused."""
        ledger = TemporalLedger()
        
        allocated = []
        for _ in range(100):
            run_id = ledger.allocate_run_id()
            allocated.append(run_id)
        
        # All should be unique
        assert len(allocated) == len(set(allocated))

    def test_ledger_sequence_numbers_unique(self):
        """Each ledger entry has unique sequence number."""
        ledger = TemporalLedger()
        
        for i in range(10):
            run_id = ledger.allocate_run_id()
            entry = ledger.seal_entry(
                run_id=run_id,
                executor_state_hash=f"state{i}",
                policy_outcome=PolicyOutcome.APPROVED,
                memory_diff_hash=f"diff{i}",
                commit_hash=f"commit{i}",
            )
            assert entry.sequence == i
        
        # Sequence numbers are consecutive
        sequences = [e.sequence for e in ledger.entries]
        assert sequences == list(range(10))


class Level8CompleteFlow:
    """End-to-end Level-8 complete flow."""

    def test_full_level_8_workflow(self):
        """
        Complete workflow demonstrating all Level-8 capabilities:
        1. Transactional memory (Phase 1)
        2. Temporal authority (Phase 2)
        3. Auditability (Phase 3)
        4. Accumulated consequence (Phase 4)
        5. Goal finality (Phase 5)
        """
        # Create all components
        memory = StagedMemoryContext()
        ledger = TemporalLedger()
        trace_store = ExecutionTraceStore()
        
        self_model = SelfModel(
            system_id="complete-test",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode=SystemMode.NORMAL.value,
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        escalation = EscalationEngine(self_model=self_model)
        goals = GoalStore()
        
        # Create executor with all authorities
        executor = Executor(
            memory=memory,
            policy_engine=DenyingPolicyEngine(),
            ledger=ledger,
            trace_store=trace_store,
            escalation_engine=escalation,
        )
        
        # Execute task
        result = executor.run("task-1", {"action": "test"})
        
        # Verify ALL mechanisms active
        # 1. Memory staging
        assert memory.snapshot_history is not None or memory.committed_buffer is not None
        
        # 2. Temporal ledger
        assert len(ledger.entries) >= 1
        assert ledger.verify_chain_integrity()
        
        # 3. Execution trace
        assert trace_store.get_trace(result.run_id) is not None
        trace = trace_store.get_trace(result.run_id)
        assert trace.is_sealed()
        
        # 4. Escalation tracking
        assert len(escalation.violation_history) >= 1
        
        # 5. Goals
        goal = goals.create_goal("g1", "Complete something")
        goals.complete_goal("g1")
        assert goal.is_finalized()
        
        # System is operational at Level-8
        logger.info("Level-8 complete flow: ALL SYSTEMS OPERATIONAL")


# Support logging
import logging
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
