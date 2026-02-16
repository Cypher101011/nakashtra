import pytest
from nakshatra.cognitive.continuity import CognitiveMemoryBridge

def test_capture_state():
    bridge = CognitiveMemoryBridge()
    
    state = bridge.capture_state(
        run_id="test-run-1",
        goals=["goal1", "goal2"],
        constraints=["constraint1"],
        recent_decisions=[{"decision": "approve"}],
    )
    
    assert state.run_id == "test-run-1"
    assert state.current_goals == ["goal1", "goal2"]
    assert len(bridge.state_history) == 1

def test_retrieve_context():
    bridge = CognitiveMemoryBridge()
    
    bridge.capture_state(
        run_id="test-run-1",
        goals=["goal1"],
        constraints=["constraint1"],
        recent_decisions=[{"decision": "approve"}],
    )
    
    context = bridge.retrieve_context(["goal"])
    assert context["goals"] == ["goal1"]
    assert context["constraints"] == ["constraint1"]

def test_has_continuity():
    bridge = CognitiveMemoryBridge()
    assert bridge.has_continuity() is False
    
    bridge.capture_state(
        run_id="test-run-1",
        goals=[],
        constraints=[],
        recent_decisions=[],
    )
    
    assert bridge.has_continuity() is True

def test_decision_trajectory():
    bridge = CognitiveMemoryBridge()
    
    bridge.capture_state(
        run_id="run-1",
        goals=[],
        constraints=[],
        recent_decisions=[{"decision": 1}],
    )
    
    bridge.capture_state(
        run_id="run-2",
        goals=[],
        constraints=[],
        recent_decisions=[{"decision": 2}],
    )
    
    trajectory = bridge.get_decision_trajectory(limit=10)
    assert len(trajectory) == 2

def test_goal_evolution():
    bridge = CognitiveMemoryBridge()
    
    bridge.capture_state(
        run_id="run-1",
        goals=["goal1"],
        constraints=[],
        recent_decisions=[],
    )
    
    bridge.capture_state(
        run_id="run-2",
        goals=["goal1", "goal2"],
        constraints=["constraint1"],
        recent_decisions=[],
    )
    
    evolution = bridge.get_goal_evolution()
    assert len(evolution) == 2
    assert evolution[-1]["constraints_count"] == 1
