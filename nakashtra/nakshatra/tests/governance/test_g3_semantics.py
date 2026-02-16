import pytest
from nakshatra.cognition.plan import Plan, Step, ActionType
from nakshatra.governance.screener import screen_plan

def create_plan(payload: str) -> Plan:
    return Plan(
        original_intent_text="test",
        steps=[Step(1, ActionType.PROPOSE_OPERATION, payload, "test step")]
    )

def test_g3_ls_allows_relative_paths():
    """
    Rule: 'ls' can list current directory or relative subdirectories.
    """
    # Safe
    assert screen_plan(create_plan("ls")).approved is True
    assert screen_plan(create_plan("ls -F")).approved is True
    assert screen_plan(create_plan("ls subfolder")).approved is True
    assert screen_plan(create_plan("ls ./subfolder")).approved is True

def test_g3_ls_denies_absolute_paths():
    """
    Rule: 'ls' cannot list arbitrary system paths.
    """
    # Unsafe
    decision = screen_plan(create_plan("ls /etc"))
    assert decision.approved is False
    assert any("SEMANTIC_VIOLATION" in r for r in decision.reason_codes)

def test_g3_ls_denies_traversal():
    """
    Rule: 'ls' cannot walk up the tree.
    """
    decision = screen_plan(create_plan("ls ../"))
    assert decision.approved is False
    assert any("SEMANTIC_VIOLATION" in r for r in decision.reason_codes)

def test_g3_mkdir_denies_root_paths():
    """
    Rule: 'mkdir' cannot touch root or absolute paths outside sandbox.
    """
    decision = screen_plan(create_plan("mkdir /usr/local/bin/hack"))
    assert decision.approved is False
    assert any("SEMANTIC_VIOLATION" in r for r in decision.reason_codes)

def test_g3_mkdir_allows_simple_names():
    """
    Rule: 'mkdir' allows standard directory names.
    """
    assert screen_plan(create_plan("mkdir project_alpha")).approved is True

def test_g3_whoami_takes_no_args():
    """
    Rule: 'whoami' accepts zero arguments.
    """
    decision = screen_plan(create_plan("whoami extra_arg"))
    assert decision.approved is False
    assert any("SEMANTIC_VIOLATION" in r for r in decision.reason_codes)
