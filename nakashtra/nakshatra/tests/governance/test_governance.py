import pytest
from unittest.mock import patch
from nakshatra.cognition.plan import Plan, Step, ActionType
from nakshatra.governance.screener import screen_plan
from nakshatra.governance.verdict import GovernanceDecision
from nakshatra.governance.capabilities import Capability

def test_governance_decision_contract():
    plan = Plan("test", [])
    decision = screen_plan(plan)
    assert isinstance(decision, GovernanceDecision)
    assert hasattr(decision, "approved")

def test_policy_allows_standard_ops():
    # FIX: Use relative path
    plan = Plan("safe", [Step(1, ActionType.PROPOSE_OPERATION, "ls -F safe_dir", "safe")])
    decision = screen_plan(plan)
    assert decision.approved is True

def test_policy_enforces_ceiling():
    plan = Plan("danger", [Step(1, ActionType.PROPOSE_OPERATION, "curl google.com", "net")])
    decision = screen_plan(plan)
    assert decision.approved is False
    assert any("UNKNOWN_COMMAND" in r for r in decision.reason_codes)

def test_policy_enforces_forbidden_combinations():
    """
    Policy: FS_WRITE + NET_ACCESS must be blocked.
    """
    # FIX: Use relative path 'temp_x' so G3 Semantic Validator doesn't block it early.
    # We want it to fail at the Policy stage, not the Validator stage.
    plan = Plan("exfiltrate", [Step(1, ActionType.PROPOSE_OPERATION, "mkdir temp_x", "write")])
    
    with patch('nakshatra.governance.capability_extractor.CapabilityExtractor.extract') as mock_extract:
        mock_extract.return_value = {Capability.FS_WRITE, Capability.NET_ACCESS}
        
        decision = screen_plan(plan)
        
        assert decision.approved is False
        reasons = " ".join(decision.reason_codes)
        assert "CAPABILITY_CEILING_VIOLATION" in reasons or "FORBIDDEN_COMBINATION" in reasons
