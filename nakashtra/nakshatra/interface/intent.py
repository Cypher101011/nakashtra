# kali_purush/interface/intent.py
from dataclasses import dataclass
from enum import Enum, auto

class IntentType(Enum):
    QUESTION = auto()
    COMMAND = auto()
    ANALYSIS = auto()
    UNKNOWN = auto()

class Route(Enum):
    DIRECT = auto()         # Simple, no planning needed (e.g., "Hello")
    PLAN_REQUIRED = auto()  # Complex, needs cognition/reasoning

@dataclass(frozen=True)
class Intent:
    """
    Immutable data object representing the parsed user intention.
    Contains no logic.
    """
    raw_text: str
    normalized_text: str
    intent_type: IntentType
    route: Route
    confidence: float = 1.0
