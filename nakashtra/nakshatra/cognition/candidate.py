from dataclasses import dataclass
from .plan import Plan

@dataclass(frozen=True)
class Candidate:
    """
    Phase C1 Wrapper.
    Wraps a proposed Plan with metadata (source, confidence).
    """
    plan: Plan
    source: str         # e.g., "static", "llm-v1", "heuristic"
    score: float        # 0.0 to 1.0 confidence
