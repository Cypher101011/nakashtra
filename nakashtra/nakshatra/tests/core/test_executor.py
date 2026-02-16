import pytest
import threading
from unittest.mock import MagicMock, patch
from nakshatra.core.executor import Executor
from nakshatra.core.states import ExecutionState, PhaseViolationError, PolicyViolationError
from nakshatra.memory.context import SessionContext
from nakshatra.core.policy import PolicyEngine, PolicyResult, PolicyDecision

# --- Fixtures ---

@pytest.fixture
def mock_memory():
    """
    Smart mock that tracks freeze state and includes all StagedMemoryContext methods.
    """
    m = MagicMock()  # Don't spec to SessionContext, create custom mock
    m.is_frozen = False
    m.staged_count = 0
    m.run_id = "test-run-id"
    
    def freeze_side_effect():
        m.is_frozen = True
    
    def unfreeze_side_effect():
        m.is_frozen = False
    
    def stage_write(role, content):
        return MagicMock(write_id="test-write-id")
    
    def commit(policy_verdict="APPROVED"):
        return ("test-hash", m.staged_count)
    
    def rollback(reason="Test"):
        return m.staged_count
    
    def snapshot():
        return MagicMock(snapshot_hash="test-snapshot-hash")
    
    def get_current_hash():
        return "test-current-hash"
    
    def get_staged_hash():
        return "test-staged-hash"
        
    m.freeze.side_effect = freeze_side_effect
    m.unfreeze.side_effect = unfreeze_side_effect
    m.stage_write.side_effect = stage_write
    m.commit.side_effect = commit
    m.rollback.side_effect = rollback
    m.snapshot.side_effect = snapshot
    m.get_current_hash.side_effect = get_current_hash
    m.get_staged_hash.side_effect = get_staged_hash
    m.get_staged_writes.return_value = []
    
    return m

@pytest.fixture
def mock_policy():
    return MagicMock(spec=PolicyEngine)

@pytest.fixture
def executor(mock_memory, mock_policy):
    return Executor(memory=mock_memory, policy_engine=mock_policy)

# --- State & Locking Tests ---

def test_executor_starts_idle(executor):
    assert executor.state == ExecutionState.IDLE

def test_executor_locks_during_run(executor):
    executor._lock.acquire()
    with pytest.raises(RuntimeError) as exc:
        executor.run("task_2", {})
    assert "Executor is already running" in str(exc.value)

def test_illegal_transition_raises_error(executor):
    with pytest.raises(PhaseViolationError):
        executor._transition(ExecutionState.EXECUTING)

# --- Phase Logic Tests ---

def test_run_success_flow(executor, mock_memory, mock_policy):
    mock_policy.evaluate.return_value = PolicyResult(PolicyDecision.ALLOW, "OK")
    
    result = executor.run("task_1", {"cmd": "ls"})
    
    assert result.success is True
    assert result.task_id == "task_1"
    
    assert mock_policy.evaluate.call_count == 2
    mock_memory.freeze.assert_called_once()
    mock_memory.unfreeze.assert_called_once()
    assert executor.state == ExecutionState.IDLE

def test_phase_invariants_during_execution(executor, mock_memory, mock_policy):
    mock_policy.evaluate.return_value = PolicyResult(PolicyDecision.ALLOW, "OK")

    with patch.object(executor, '_pre_check', wraps=executor._pre_check) as mock_pre, \
         patch.object(executor, '_execute_step', wraps=executor._execute_step) as mock_exec, \
         patch.object(executor, '_post_commit', wraps=executor._post_commit) as mock_post:
        
        executor.run("task_1", {})
        
        mock_pre.assert_called_once()
        mock_exec.assert_called_once()
        mock_post.assert_called_once()

# --- Policy Enforcement Tests ---

def test_executor_aborts_if_policy_denies_pre_check(executor, mock_memory, mock_policy):
    mock_policy.evaluate.return_value = PolicyResult(PolicyDecision.DENY, "Bad Input", "rule-1")
    
    result = executor.run("task_fail", {})
    
    assert result.success is False
    assert result.policy_denied is True
    assert result.failed_phase == ExecutionState.PRE_CHECK
    assert "Policy denied PRE_CHECK" in result.error
    
    mock_memory.freeze.assert_not_called()

def test_executor_aborts_if_policy_denies_post_commit(executor, mock_memory, mock_policy):
    mock_policy.evaluate.side_effect = [
        PolicyResult(PolicyDecision.ALLOW, "OK"),       
        PolicyResult(PolicyDecision.DENY, "Bad Output", "rule-2")
    ]
    
    result = executor.run("task_fail_post", {})
    
    assert result.success is False
    assert result.policy_denied is True
    assert result.failed_phase == ExecutionState.POST_COMMIT
    
    mock_memory.freeze.assert_called()

# --- Error Handling Tests ---

def test_executor_handles_failure_in_execution(executor, mock_memory, mock_policy):
    """
    Contract: Runtime crashes are caught, memory is cleaned up.
    """
    # FIX: Explicitly pass mock_policy and set to ALLOW so we reach execution
    mock_policy.evaluate.return_value = PolicyResult(PolicyDecision.ALLOW, "OK")
    
    with patch.object(executor, '_execute_step', side_effect=ValueError("Boom")):
        result = executor.run("task_crash", {})
        
        assert result.success is False
        assert result.policy_denied is False
        assert result.error == "Boom"
        assert result.failed_phase == ExecutionState.EXECUTING
        
        # Ensure cleanup happened
        mock_memory.unfreeze.assert_called()
