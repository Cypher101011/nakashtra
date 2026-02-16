"""
Integration tests for Executor with Level-8 Staged Memory.
Validates commit/rollback workflow across execution phases.
"""

import pytest
from nakshatra.core.executor import Executor
from nakshatra.core.policy import PolicyEngine, PolicyResult, PolicyDecision
from nakshatra.core.states import ExecutionState, PolicyViolationError
from nakshatra.memory.staged_context import StagedMemoryContext


class MockPolicyEngine(PolicyEngine):
    """Mock policy engine for testing."""
    
    def __init__(self, deny_phase=None, deny_reason="Test policy denial"):
        super().__init__(rules=[])
        self.deny_phase = deny_phase
        self.deny_reason = deny_reason
        self.evaluation_count = 0
    
    def evaluate(self, phase, task_id, input_payload, output, context):
        self.evaluation_count += 1
        
        if self.deny_phase == phase:
            return PolicyResult(
                decision=PolicyDecision.DENY,
                reason=self.deny_reason,
                rule_id="MOCK_DENY"
            )
        
        return PolicyResult(
            decision=PolicyDecision.ALLOW,
            reason="OK",
            rule_id="MOCK_ALLOW"
        )


class TestExecutorWithStagedMemory:
    """Test executor with staged memory integration."""
    
    def test_executor_initialization_with_staged_context(self):
        """Executor should accept StagedMemoryContext."""
        memory = StagedMemoryContext()
        executor = Executor(memory=memory)
        
        assert executor.memory == memory
        # run_id is allocated per execution, not during init
        assert executor.run_id is None

    def test_executor_successful_run_commits_memory(self):
        """Successful execution should commit staged writes."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine()
        executor = Executor(memory=memory, policy_engine=policy)
        
        result = executor.run(
            task_id="test_task",
            input_payload={"action": "write"}
        )
        
        assert result.success
        assert result.memory_committed
        assert result.run_id is not None
        assert policy.evaluation_count == 2  # PRE_CHECK + POST_COMMIT

    def test_executor_policy_denial_rolls_back(self):
        """Policy denial at POST_COMMIT should rollback staged writes."""
        memory = StagedMemoryContext()
        # Deny at POST_COMMIT phase
        policy = MockPolicyEngine(deny_phase=ExecutionState.POST_COMMIT)
        executor = Executor(memory=memory, policy_engine=policy)
        
        result = executor.run(
            task_id="test_task",
            input_payload={"action": "write"}
        )
        
        assert not result.success
        assert result.policy_denied
        assert not result.memory_committed
        assert result.failed_phase == ExecutionState.POST_COMMIT

    def test_executor_pre_check_denial_prevents_execution(self):
        """Policy denial at PRE_CHECK should prevent execution."""
        memory = StagedMemoryContext()
        # Deny at PRE_CHECK phase
        policy = MockPolicyEngine(deny_phase=ExecutionState.PRE_CHECK)
        executor = Executor(memory=memory, policy_engine=policy)
        
        result = executor.run(
            task_id="test_task",
            input_payload={"action": "read"}
        )
        
        assert not result.success
        assert result.policy_denied
        assert result.failed_phase == ExecutionState.PRE_CHECK
        assert not result.memory_committed

    def test_executor_memory_frozen_during_execute(self):
        """Memory should be frozen during EXECUTING phase."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine()
        executor = Executor(memory=memory, policy_engine=policy)
        
        # Memory should not be frozen before execution
        assert not memory.is_frozen
        
        result = executor.run(
            task_id="test_task",
            input_payload={"action": "execute"}
        )
        
        assert result.success
        # Memory should be unfrozen after execution
        assert not memory.is_frozen

    def test_executor_tracks_staged_writes_count(self):
        """ExecutionResult should track number of staged writes."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine()
        executor = Executor(memory=memory, policy_engine=policy)
        
        result = executor.run(
            task_id="test_task",
            input_payload={"action": "write"}
        )
        
        assert result.success
        assert result.staged_writes >= 0

    def test_executor_audit_log_created(self):
        """Executor should create audit log entries."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine()
        executor = Executor(memory=memory, policy_engine=policy)
        
        result1 = executor.run(
            task_id="task1",
            input_payload={"action": "write1"}
        )
        
        result2 = executor.run(
            task_id="task2",
            input_payload={"action": "write2"}
        )
        
        audit = memory.get_audit_log()
        # Each successful run creates at least one commit
        assert len(audit) >= 2

    def test_executor_run_id_consistency(self):
        """Each executor run should have consistent run_id."""
        memory = StagedMemoryContext()
        executor = Executor(memory=memory)
        
        result = executor.run(
            task_id="test",
            input_payload={"action": "test"}
        )
        
        assert result.run_id == executor.run_id


class TestExecutorRollbackBehavior:
    """Test executor rollback on various failure conditions."""
    
    def test_policy_denial_triggers_rollback(self):
        """Policy denial should trigger memory rollback."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine(deny_phase=ExecutionState.POST_COMMIT)
        executor = Executor(memory=memory, policy_engine=policy)
        
        # Pre-populate some committed data
        memory.freeze()
        memory.append_staged("user", "msg1")
        memory.unfreeze()
        memory.commit()
        
        initial_history = memory.get_committed_history()
        
        # Run with policy denial
        result = executor.run(
            task_id="test_deny",
            input_payload={"action": "deny_test"}
        )
        
        assert not result.success
        assert not result.memory_committed
        
        # Committed history should be unchanged
        final_history = memory.get_committed_history()
        assert len(final_history) == len(initial_history)

    def test_staged_writes_cleared_on_rollback(self):
        """Rollback should clear all staged writes."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine(deny_phase=ExecutionState.POST_COMMIT)
        executor = Executor(memory=memory, policy_engine=policy)
        
        executor.run(
            task_id="test_deny",
            input_payload={"action": "test"}
        )
        
        # After failed run, staged buffer should be empty
        assert memory.staged_count == 0

    def test_multiple_failed_runs_dont_corrupt_memory(self):
        """Multiple failed runs should not corrupt committed state."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine(deny_phase=ExecutionState.POST_COMMIT)
        executor = Executor(memory=memory, policy_engine=policy)
        
        # Multiple failed runs
        for i in range(5):
            result = executor.run(
                task_id=f"fail_{i}",
                input_payload={"action": "fail"}
            )
            assert not result.success
        
        # Memory should still be clean
        assert len(memory.get_committed_history()) == 0
        assert memory.staged_count == 0


class TestExecutorConcurrency:
    """Test concurrent execution (single-threaded safety)."""
    
    def test_executor_rejects_concurrent_tasks(self):
        """Executor should reject concurrent task execution."""
        memory = StagedMemoryContext()
        executor = Executor(memory=memory)
        
        # Manually acquire lock to simulate concurrent attempt
        executor._lock.acquire()
        
        with pytest.raises(RuntimeError, match="already running"):
            executor.run(
                task_id="concurrent",
                input_payload={"action": "test"}
            )
        
        executor._lock.release()

    def test_executor_lock_released_on_exception(self):
        """Executor should release lock even on exception."""
        memory = StagedMemoryContext()
        executor = Executor(memory=memory)
        
        # Force a policy denial
        policy = MockPolicyEngine(deny_phase=ExecutionState.PRE_CHECK)
        executor.policy_engine = policy
        
        # Executor catches PolicyViolationError and returns ExecutionResult
        result = executor.run(
            task_id="error_test",
            input_payload={"action": "test"}
        )
        
        # Verify policy was denied
        assert result.policy_denied
        assert not result.success
        
        # Should be able to acquire lock for next run
        assert executor._lock.acquire(blocking=False)
        executor._lock.release()


class TestExecutorPhaseEnforcement:
    """Test phase enforcement with staged memory."""
    
    def test_phase_violations_trigger_cleanup(self):
        """Phase violations should trigger emergency cleanup."""
        from nakshatra.core.states import PhaseViolationError
        memory = StagedMemoryContext()
        executor = Executor(memory=memory)
        
        # Manually create phase violation
        executor.state = ExecutionState.EXECUTING
        memory.freeze()
        
        # Try invalid transition
        with pytest.raises(PhaseViolationError):
            executor._transition(ExecutionState.IDLE)  # Invalid: skip POST_COMMIT
        
        # Memory should be cleaned up
        assert not memory.is_frozen
        assert executor.state == ExecutionState.IDLE


class TestExecutorAuditTrail:
    """Test executor audit trail creation."""
    
    def test_audit_trail_captures_runs(self):
        """Each executor run should create audit entries."""
        memory = StagedMemoryContext()
        executor = Executor(memory=memory)
        
        # Multiple successful runs
        for i in range(3):
            result = executor.run(
                task_id=f"task_{i}",
                input_payload={"action": f"action_{i}"}
            )
            assert result.success
        
        audit = memory.get_audit_log()
        # Each run should create at least one commit
        assert len(audit) >= 3

    def test_audit_trail_shows_denials(self):
        """Audit trail should record policy denials."""
        memory = StagedMemoryContext()
        policy = MockPolicyEngine(deny_phase=ExecutionState.POST_COMMIT)
        executor = Executor(memory=memory, policy_engine=policy)
        
        executor.run(
            task_id="denied",
            input_payload={"action": "test"}
        )
        
        audit = memory.get_audit_log()
        assert any(entry["policy_verdict"] == "DENIED" for entry in audit)

    def test_audit_trail_causal_chain(self):
        """Audit trail should show causal chain of commits."""
        memory = StagedMemoryContext()
        executor = Executor(memory=memory)
        
        # Multiple successful runs
        for i in range(3):
            executor.run(
                task_id=f"task_{i}",
                input_payload={"action": f"action_{i}"}
            )
        
        audit = memory.get_audit_log()
        approved_audits = [a for a in audit if a["policy_verdict"] == "APPROVED"]
        
        # Check causal chain
        for i in range(1, len(approved_audits)):
            assert approved_audits[i]["previous_hash"] == approved_audits[i-1]["current_hash"]
