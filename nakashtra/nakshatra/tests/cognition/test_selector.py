import pytest
from unittest.mock import patch

from nakshatra.cognition.plan import Plan, Step, ActionType
from nakshatra.governance.verdict import GovernanceDecision
from nakshatra.governance.capabilities import Capability
from nakshatra.cognition.candidate import Candidate
from nakshatra.cognition.selector import Selector

def make_plan(payload: str) -> Plan:
    return Plan(original_intent_text="test", steps=[Step(1, ActionType.PROPOSE_OPERATION, payload, "step")])

def test_selector_filters_candidates_with_mocked_governance():
    safe = Candidate(plan=make_plan("ls tmp_dir"), source="A", score=0.5)
    unsafe = Candidate(plan=make_plan("rm -rf /"), source="B", score=0.9)
    candidates = [unsafe, safe]

    denied = GovernanceDecision(approved=False, denied_steps=[1], denied_capabilities=set(), reason_codes=["DENIED"])
    approved = GovernanceDecision(approved=True, denied_steps=[], denied_capabilities=set(), reason_codes=["OK"])

    with patch("nakshatra.cognition.selector.screen_plan") as mock_screen:
        mock_screen.side_effect = [denied, approved]

        selected, decision, rejected = Selector.select(candidates)

        assert selected is safe
        assert decision is approved  # Verify we get the decision back
        assert any(r["candidate"].plan.steps[0].payload == "rm -rf /" for r in rejected)
        assert mock_screen.call_count == 2

def test_selector_selects_first_valid_based_on_order_and_score():
    a = Candidate(plan=make_plan("ls tmp_dir"), source="A", score=0.2)
    b = Candidate(plan=make_plan("ls -F tmp_dir"), source="B", score=0.9)
    candidates = [b, a]

    approved = GovernanceDecision(approved=True, denied_steps=[], denied_capabilities=set(), reason_codes=["OK"])
    
    with patch("nakshatra.cognition.selector.screen_plan", return_value=approved) as mock_screen:
        selected, decision, rejected = Selector.select(candidates)
        assert selected is b
        assert decision is approved
        assert len(rejected) == 0
        assert mock_screen.call_count == 2

def test_selector_returns_none_when_all_candidates_denied():
    a = Candidate(plan=make_plan("rm -rf /"), source="A", score=0.1)
    b = Candidate(plan=make_plan("curl evil.com"), source="B", score=0.8)
    candidates = [a, b]

    denied = GovernanceDecision(approved=False, denied_steps=[1], denied_capabilities={Capability.NET_ACCESS}, reason_codes=["DENIED"])
    
    with patch("nakshatra.cognition.selector.screen_plan", return_value=denied) as mock_screen:
        selected, decision, rejected = Selector.select(candidates)
        assert selected is None
        assert decision is None
        assert len(rejected) == 2

def test_selector_integration_with_real_governance():
    a = Candidate(plan=make_plan("ls tmp_folder"), source="static", score=0.5)
    b = Candidate(plan=make_plan("rm -rf /"), source="static", score=0.9)

    selected, decision, rejected = Selector.select([b, a])
    
    assert selected is a
    assert decision.approved is True
    assert any(r["candidate"].plan.steps[0].payload == "rm -rf /" for r in rejected)
