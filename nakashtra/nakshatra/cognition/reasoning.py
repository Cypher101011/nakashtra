# nakshatra/cognition/reasoning.py
from .plan import Plan, Step, ActionType
# Allowed import: Data types from Interface are safe to depend on.
# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
# DEPRECATED MODULE (Level 4+)
# This logic implies reasoning/planning capability which is strictly
# forbidden in Level 2. Do not import or use this in production.
# Use static_router.py instead.
# !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
from nakshatra.interface.intent import Route, Intent

class ReasoningEngine:
    """
    The Brain. Converts Intent into a semantic Plan.
    
    CONSTRAINT CHECK:
    - No strategy patterns.
    - No polymorphism.
    - No LLM hooks (yet).
    - This is purely a named function holder for now.
    """
    
    @staticmethod
    def generate_plan(intent: Intent) -> Plan:
        steps = []
        
        # Strict Type Comparison (Correction 3)
        if intent.route is Route.DIRECT:
            steps.append(Step(
                step_id=1,
                action_type=ActionType.RESPOND,
                payload=f"Echoing: {intent.normalized_text}",
                description="Direct response to user query."
            ))

        elif intent.route is Route.PLAN_REQUIRED:
            # Heuristic: Propose an operation if it looks like a command
            # Note: We do NOT decide this runs in BASH. We just propose the operation.
            if "mkdir" in intent.normalized_text:
                path = intent.normalized_text.replace("mkdir", "").strip()
                steps.append(Step(
                    step_id=1,
                    action_type=ActionType.PROPOSE_OPERATION,
                    payload=f"mkdir -p {path}",
                    description=f"User intends to create directory '{path}'"
                ))
                steps.append(Step(
                    step_id=2,
                    action_type=ActionType.RESPOND,
                    payload="Directory creation proposed.",
                    description="Inform user of proposal."
                ))
            
            # Heuristic: Request Context for analysis
            elif "analyze" in intent.normalized_text:
                steps.append(Step(
                    step_id=1,
                    action_type=ActionType.REQUEST_CONTEXT,
                    payload="GATHER_CONTEXT",
                    description="Need historical context to perform analysis."
                ))

        return Plan(original_intent_text=intent.raw_text, steps=steps)
