import pytest
from nakshatra.interface.handler import handle_input
from nakshatra.interface.intent import IntentType, Route

def test_handler_normalization():
    """
    Architectural Invariant: Input is normalized before processing.
    """
    raw_text = "   MKDIR   TeSt_DiR   "
    intent = handle_input(raw_text)
    
    assert intent.normalized_text == "mkdir test_dir"
    # Note: Depending on your Router config, this might classify as COMMAND
    # Phase 2/3 uses heuristics in router.py
    assert intent.intent_type == IntentType.COMMAND
