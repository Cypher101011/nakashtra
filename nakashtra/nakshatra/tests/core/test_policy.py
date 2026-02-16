import pytest
from nakshatra.core.policy import PolicyEngine, PolicyResult, PolicyDecision, PolicyRule
from nakshatra.core.states import ExecutionState

# --- Mock Rules for Testing ---

class AlwaysAllowRule:
    rule_id = "always-allow"
    
    def evaluate(self, **kwargs) -> PolicyResult:
        return PolicyResult(PolicyDecision.ALLOW, "Always allowed", self.rule_id)

class AlwaysDenyRule:
    rule_id = "always-deny"
    
    def evaluate(self, **kwargs) -> PolicyResult:
        return PolicyResult(PolicyDecision.DENY, "Always denied", self.rule_id)

class PhaseSpecificRule:
    """Denies only in PRE_CHECK, allows in others."""
    rule_id = "phase-check"
    
    def evaluate(self, phase: ExecutionState, **kwargs) -> PolicyResult:
        if phase == ExecutionState.PRE_CHECK:
            return PolicyResult(PolicyDecision.DENY, "Blocked in PRE", self.rule_id)
        return PolicyResult(PolicyDecision.ALLOW, "Allowed otherwise", self.rule_id)

# --- Tests ---

def test_engine_allows_when_all_rules_pass():
    engine = PolicyEngine(rules=[AlwaysAllowRule(), AlwaysAllowRule()])
    
    result = engine.evaluate(
        phase=ExecutionState.PRE_CHECK,
        task_id="t1",
        input_payload={},
        output=None,
        context={}
    )
    
    assert result.decision == PolicyDecision.ALLOW
    assert result.reason == "All policy rules passed"

def test_engine_denies_on_first_failure():
    engine = PolicyEngine(rules=[
        AlwaysAllowRule(),
        AlwaysDenyRule(), 
        AlwaysAllowRule() 
    ])
    
    result = engine.evaluate(
        phase=ExecutionState.PRE_CHECK,
        task_id="t1",
        input_payload={},
        output=None,
        context={}
    )
    
    assert result.decision == PolicyDecision.DENY
    assert result.rule_id == "always-deny"

def test_engine_respects_phase_context():
    engine = PolicyEngine(rules=[PhaseSpecificRule()])
    
    # 1. Test PRE_CHECK (Should Deny)
    res_pre = engine.evaluate(
        phase=ExecutionState.PRE_CHECK,
        task_id="t1",
        input_payload={},
        output=None,
        context={}
    )
    assert res_pre.decision == PolicyDecision.DENY
    
    # 2. Test POST_COMMIT (Should Allow)
    res_post = engine.evaluate(
        phase=ExecutionState.POST_COMMIT,
        task_id="t1",
        input_payload={},
        output="success",
        context={}
    )
    assert res_post.decision == PolicyDecision.ALLOW

def test_engine_handles_empty_rules_explicitly():
    """
    Contract: No rules = Implicit Allow (with specific reason).
    """
    engine = PolicyEngine(rules=[])
    result = engine.evaluate(
        phase=ExecutionState.PRE_CHECK,
        task_id="t1",
        input_payload={},
        output=None,
        context={}
    )
    assert result.decision == PolicyDecision.ALLOW
    assert result.reason == "No policy rules configured (implicit allow)"

def test_engine_raises_on_invalid_rule_return():
    """
    Contract: The engine defends itself against malformed rules.
    """
    class BadRule:
        rule_id = "bad"
        def evaluate(self, **kwargs):
            return "ALLOW" # Not a PolicyResult object

    engine = PolicyEngine(rules=[BadRule()])
    
    with pytest.raises(TypeError) as exc:
        engine.evaluate(
            phase=ExecutionState.PRE_CHECK,
            task_id="t1",
            input_payload={},
            output=None,
            context={}
        )
    assert "returned invalid result" in str(exc.value)
