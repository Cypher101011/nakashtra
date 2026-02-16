# kali_purush/cognition/plan.py
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List

class ActionType(Enum):
    RESPOND = auto()            # Talk to the user
    PROPOSE_OPERATION = auto()  # Suggest a change to the world (files, shell, etc.)
    REQUEST_CONTEXT = auto()    # Ask for internal info/memory
    # No SHELL, No WRITE_FILE. Cognition doesn't know those exist yet.

@dataclass(frozen=True)
class Step:
    """
    A single unit of proposed work.
    """
    step_id: int
    action_type: ActionType
    payload: str        # The content (e.g., "mkdir secret_base")
    description: str    # The reasoning ("We need a secure dir")

@dataclass
class Plan:
    """
    The complete strategy.
    """
    original_intent_text: str
    steps: List[Step] = field(default_factory=list)
    
    def is_empty(self) -> bool:
        return len(self.steps) == 0
