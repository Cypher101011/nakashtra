from typing import Dict, Optional
from nakshatra.interface.intent import Intent, IntentType
from nakshatra.cognition.plan import Plan, Step, ActionType

class StaticRouter:
    """
    Level 2 Cognition Component.
    Deterministic mapping from intent → predefined execution plan.
    No reasoning. No mutation. No side effects.
    """

    @staticmethod
    def route(intent: Intent) -> Plan:
        """
        Maps an Intent to a strict, single-step Plan.
        """
        text = intent.normalized_text.strip()
        steps = []
        
        # 1. RECIPE: MKDIR
        if text.startswith("mkdir "):
            path = text[6:].strip() # rigid parsing
            if path:
                # Deterministic Recipe
                steps.append(Step(
                    step_id=1,
                    action_type=ActionType.PROPOSE_OPERATION,
                    payload=f"mkdir -p {path}",
                    description=f"Static Route: Create directory '{path}'"
                ))

        # 2. RECIPE: LS (List Directory)
        elif text == "ls" or text.startswith("ls "):
            target = text[3:].strip() if len(text) > 2 else "."
            steps.append(Step(
                step_id=1,
                action_type=ActionType.PROPOSE_OPERATION,
                payload=f"ls -F {target}",
                description=f"Static Route: List directory '{target}'"
            ))

        # 3. RECIPE: IDENTITY (Whoami)
        elif text == "whoami":
            steps.append(Step(
                step_id=1,
                action_type=ActionType.PROPOSE_OPERATION,
                payload="whoami",
                description="Static Route: Check identity"
            ))

        # 4. FALLBACK: ECHO/RESPOND (For unknown commands)
        else:
            # If we don't know it, we just echo it back as a response.
            # We do NOT try to execute unknown commands.
            steps.append(Step(
                step_id=1,
                action_type=ActionType.RESPOND,
                payload=f"Level 2 Static Router: I do not have a recipe for '{text}'.",
                description="Fallback response."
            ))

        return Plan(original_intent_text=intent.raw_text, steps=steps)
