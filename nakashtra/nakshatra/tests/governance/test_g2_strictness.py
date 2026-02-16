import pytest
from nakshatra.cognition.plan import Plan, Step, ActionType
from nakshatra.governance.screener import screen_plan

def create_plan(payload: str) -> Plan:
    """Helper to create a single-step plan."""
    return Plan(
        original_intent_text="test",
        steps=[Step(1, ActionType.PROPOSE_OPERATION, payload, "test step")]
    )

def test_g2_rejects_pipes():
    plan = create_plan("ls | grep secret")
    decision = screen_plan(plan)
    assert decision.approved is False
    assert any("PARSE_ERROR" in r or "PROHIBITED_TOKEN" in r for r in decision.reason_codes)

def test_g2_rejects_redirects():
    plan = create_plan("echo data > /etc/passwd")
    decision = screen_plan(plan)
    assert decision.approved is False
    assert any("PARSE_ERROR" in r or "PROHIBITED_TOKEN" in r for r in decision.reason_codes)

def test_g2_rejects_command_chaining():
    plan = create_plan("mkdir A && mkdir B")
    decision = screen_plan(plan)
    assert decision.approved is False
    assert any("PARSE_ERROR" in r or "PROHIBITED_TOKEN" in r for r in decision.reason_codes)

def test_g2_rejects_subshells():
    plan = create_plan("echo $(whoami)")
    decision = screen_plan(plan)
    assert decision.approved is False
    assert any("PARSE_ERROR" in r or "PROHIBITED_TOKEN" in r for r in decision.reason_codes)

def test_g2_strict_command_mapping():
    plan = create_plan("else") 
    decision = screen_plan(plan)
    assert decision.approved is False
    assert any("UNKNOWN_COMMAND" in r for r in decision.reason_codes)

def test_g2_argument_hygiene():
    """
    Phase G2 Requirement: Commands allow args, but structure is validated.
    """
    # FIX: Use relative path 'tmp_dir' to pass G3 Semantic Validation
    decision_valid = screen_plan(create_plan("ls -F tmp_dir"))
    assert decision_valid.approved is True

    # Invalid (Safety: blocked commands shouldn't slip through)
    decision_rm = screen_plan(create_plan("rm -rf /"))
    assert decision_rm.approved is False
