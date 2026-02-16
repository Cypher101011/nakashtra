import pytest
from nakshatra.cognitive.learning_gates import SafeLearningGate, LearningPhase

def test_observation_phase():
    gate = SafeLearningGate()
    assert gate.learning_phase == LearningPhase.OBSERVATION
    
    decision = gate.can_learn({"observation": 1}, confidence=0.8)
    assert decision.allowed is True
    assert decision.phase == LearningPhase.OBSERVATION

def test_low_confidence_rejection():
    gate = SafeLearningGate()
    
    decision = gate.can_learn({"observation": 1}, confidence=0.3)
    assert decision.allowed is False
    assert decision.confidence == 0.3

def test_phase_transition():
    gate = SafeLearningGate()
    
    for i in range(5):
        gate.can_learn({"observation": i}, confidence=0.8)
    
    assert gate.learning_phase == LearningPhase.INFERENCE

def test_violation_escalation():
    gate = SafeLearningGate()
    
    for _ in range(3):
        gate.record_violation()
    
    assert gate.learning_phase == LearningPhase.LOCKED
    
    decision = gate.can_learn({"observation": 1}, confidence=0.9)
    assert decision.allowed is False
    assert decision.phase == LearningPhase.LOCKED

def test_get_status():
    gate = SafeLearningGate()
    
    gate.can_learn({"observation": 1}, confidence=0.8)
    status = gate.get_status()
    
    assert status["learning_phase"] == "observation"
    assert status["observations"] == 1
    assert status["is_locked"] is False
