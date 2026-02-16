import pytest
from nakshatra.cognitive.adaptation import AdaptationEngine, AdaptationRule

def test_propose_rule():
    engine = AdaptationEngine()
    
    rule = engine.propose_rule(
        trigger="phase:executing",
        action="increase_strictness",
        confidence=0.85,
        evidence={"violation_count": 3},
    )
    
    assert rule.rule_id is not None
    assert rule.confidence == 0.85
    assert len(engine.rule_history) == 1

def test_accept_rule():
    engine = AdaptationEngine()
    
    rule = engine.propose_rule(
        trigger="phase:executing",
        action="increase_strictness",
        confidence=0.85,
        evidence={},
    )
    
    accepted = engine.accept_rule(rule)
    assert accepted is True
    assert rule.rule_id in engine.rules

def test_reject_low_confidence_rule():
    engine = AdaptationEngine()
    
    rule = engine.propose_rule(
        trigger="phase:executing",
        action="increase_strictness",
        confidence=0.5,
        evidence={},
    )
    
    accepted = engine.accept_rule(rule)
    assert accepted is False

def test_apply_rule_tracking():
    engine = AdaptationEngine()
    
    rule = engine.propose_rule(
        trigger="phase:executing",
        action="increase_strictness",
        confidence=0.85,
        evidence={},
    )
    
    engine.accept_rule(rule)
    
    engine.apply_rule(rule.rule_id, success=True)
    assert rule.applied_count == 1
    assert rule.success_count == 1
    
    engine.apply_rule(rule.rule_id, success=False)
    assert rule.applied_count == 2
    assert rule.success_count == 1

def test_success_rate_calculation():
    engine = AdaptationEngine()
    
    rule = engine.propose_rule(
        trigger="test",
        action="test",
        confidence=0.85,
        evidence={},
    )
    
    engine.accept_rule(rule)
    
    for _ in range(3):
        engine.apply_rule(rule.rule_id, success=True)
    
    assert rule.get_success_rate() == 1.0

def test_get_applicable_rules():
    engine = AdaptationEngine()
    
    rule = engine.propose_rule(
        trigger="phase:executing",
        action="increase_strictness",
        confidence=0.85,
        evidence={},
    )
    
    engine.accept_rule(rule)
    engine.apply_rule(rule.rule_id, success=True)
    
    context = {"phase": "executing"}
    applicable = engine.get_applicable_rules(context)
    
    assert len(applicable) > 0

def test_get_status():
    engine = AdaptationEngine()
    
    rule = engine.propose_rule(
        trigger="phase:executing",
        action="increase_strictness",
        confidence=0.85,
        evidence={},
    )
    
    engine.accept_rule(rule)
    
    status = engine.get_status()
    assert status["total_rules"] == 1
    assert status["valid_rules"] >= 0
