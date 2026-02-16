from dataclasses import dataclass, field
from typing import List, Set
from .capabilities import Capability

@dataclass(frozen=True)
class GovernanceDecision:
    """
    The final, immutable judgment from Governance.
    """
    approved: bool
    denied_steps: List[int] = field(default_factory=list)
    denied_capabilities: Set[Capability] = field(default_factory=set)
    reason_codes: List[str] = field(default_factory=list)

    @property
    def is_allowed(self) -> bool:
        """Alias for approved to match Gate expectation."""
        return self.approved

    def describe_failure(self) -> str:
        """Helper for logging."""
        if self.approved:
            return "Approved"
        return f"Denied: {', '.join(self.reason_codes)} (Steps: {self.denied_steps})"
