from typing import List, Union, Any
from .candidate import Candidate
from .plan import Plan, Step, ActionType

class HeuristicGenerator:
    """
    Phase C1.1 Producer.
    Deterministically expands simple intents into multiple Candidate Plans.
    """

    # Static Knowledge Base (Intent -> List of (Command, Score))
    KNOWLEDGE_BASE = {
        "list files": [
            ("ls", 0.9),           # Simple, high confidence
            ("ls -F", 0.8),        # Informative
            ("ls -la", 0.7),       # Verbose
            ("ls /etc", 0.1),      # Unsafe (Testing Governance filtering)
        ],
        "who am i": [
            ("whoami", 1.0),
        ],
        "create project": [
            ("mkdir project", 0.9),
            ("mkdir project_alpha", 0.8),
            ("mkdir /project", 0.1), # Unsafe absolute path
        ]
    }

    @staticmethod
    def generate(intent_input: Any) -> List[Candidate]:
        """
        Generates candidates from an Intent object or a raw string.
        """
        # 1. Extract text safely (Handle Intent objects vs Strings)
        if hasattr(intent_input, "normalized_text"):
            # It's an Intent object
            text = intent_input.normalized_text
        else:
            # It's a string (or something else)
            text = str(intent_input)

        clean_intent = text.strip().lower()
        candidates = []

        if clean_intent in HeuristicGenerator.KNOWLEDGE_BASE:
            variations = HeuristicGenerator.KNOWLEDGE_BASE[clean_intent]
            
            for command, score in variations:
                # Create the Plan
                steps = [
                    Step(1, ActionType.PROPOSE_OPERATION, command, f"Execute {command}")
                ]
                plan = Plan(original_intent_text=clean_intent, steps=steps)
                
                # Wrap in Candidate
                candidates.append(Candidate(
                    plan=plan,
                    source="heuristic",
                    score=score
                ))

        return candidates
