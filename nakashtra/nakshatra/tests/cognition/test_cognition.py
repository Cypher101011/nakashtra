import pytest
from nakshatra.interface.handler import handle_input
from nakshatra.cognition.static_router import StaticRouter
from nakshatra.cognition.plan import ActionType

def test_router_determinism():
    intent = handle_input("mkdir test_project")
    plan1 = StaticRouter.route(intent)
    plan2 = StaticRouter.route(intent)
    
    assert len(plan1.steps) == len(plan2.steps)
    assert plan1.steps[0].payload == plan2.steps[0].payload

def test_router_unknown_intent_fallback():
    intent = handle_input("make me a sandwich") 
    plan = StaticRouter.route(intent)
    
    assert len(plan.steps) == 1
    assert plan.steps[0].action_type == ActionType.RESPOND
