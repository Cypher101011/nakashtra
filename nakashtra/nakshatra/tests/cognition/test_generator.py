import pytest
from nakshatra.cognition.generator import HeuristicGenerator
from nakshatra.cognition.candidate import Candidate
from nakshatra.cognition.plan import Plan, ActionType
from nakshatra.interface.intent import Intent, IntentType

def test_generator_returns_candidates_list():
    candidates = HeuristicGenerator.generate("list files")
    assert isinstance(candidates, list)
    assert all(isinstance(c, Candidate) for c in candidates)
    assert len(candidates) > 0

def test_generator_accepts_intent_object():
    """
    Contract: generate() handles the Intent class produced by the interface layer.
    """
    # FIX: Provide 'raw_text' and 'route' as required by the constructor
    intent = Intent(
        raw_text="List Files", 
        route="COMMAND", 
        intent_type=IntentType.COMMAND, 
        normalized_text="list files"
    )
    
    candidates = HeuristicGenerator.generate(intent)
    
    assert len(candidates) > 0
    payloads = [c.plan.steps[0].payload for c in candidates]
    assert "ls" in payloads

def test_generator_expands_single_intent_to_multiple_options():
    candidates = HeuristicGenerator.generate("list files")
    
    payloads = [c.plan.steps[0].payload for c in candidates]
    assert "ls" in payloads
    assert "ls -F" in payloads
    
    assert candidates[0].score != candidates[1].score or candidates[0].plan != candidates[1].plan

def test_generator_handles_unknown_intent():
    candidates = HeuristicGenerator.generate("make me a sandwich")
    assert isinstance(candidates, list)
    assert len(candidates) == 0

def test_generator_assigns_static_metadata():
    candidates = HeuristicGenerator.generate("who am i")
    assert len(candidates) > 0
    candidate = candidates[0]
    
    assert candidate.source == "heuristic"
    assert 0.0 <= candidate.score <= 1.0
