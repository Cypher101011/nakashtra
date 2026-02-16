import pytest
from nakshatra.runtime.runner import Runner
from nakshatra.runtime.result import ExecutionResult
from nakshatra.cognition.plan import Plan, Step, ActionType
from nakshatra.governance.verdict import GovernanceDecision

def test_runner_obeys_governance_denial():
    """
    Invariant: If Governance denies, Runtime does NOTHING.
    """
    plan = Plan("bad plan", [Step(1, ActionType.PROPOSE_OPERATION, "rm /", "bad")])
    
    # Create a DENIED decision
    decision = GovernanceDecision(
        approved=False,
        reason_codes=["Manual Block"]
    )
    
    result = Runner.run(plan, decision)
    
    assert result.success is False
    assert result.allowed is False
    assert result.blocked_steps == [1]

def test_runner_handles_noop_plans():
    """
    Invariant: Plans with no operations are not 'executed'.
    """
    plan = Plan("chat", [Step(1, ActionType.RESPOND, "Hello", "chat")])
    decision = GovernanceDecision(approved=True)
    
    result = Runner.run(plan, decision)
    
    assert result.success is False
    assert result.allowed is True
    assert "No executable steps" in result.reason
