# nakshatra/cognition/planner.py
# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
# DEPRECATED MODULE (Level 4+)
# This logic implies reasoning/planning capability which is strictly
# forbidden in Level 2. Do not import or use this in production.
# Use static_router.py instead.
# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
from .plan import Plan
from .reasoning import ReasoningEngine
# It is safe to import Intent for type hinting since Interface is the upstream data source
from nakshatra.interface.intent import Intent

def create_plan(intent: Intent) -> Plan:
    """
    Public Entry Point.
    Accepts an Intent, returns a semantic Plan.
    Does NOT execute.
    """
    if not intent:
        raise ValueError("Cannot plan for None intent.")
        
    return ReasoningEngine.generate_plan(intent)
