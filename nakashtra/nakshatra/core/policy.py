from enum import Enum, auto
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Protocol

# FIX: Import from new shared module
from nakshatra.core.states import ExecutionState

class PolicyDecision(Enum):
    ALLOW = auto()
    DENY = auto()

@dataclass(frozen=True)
class PolicyResult:
    decision: PolicyDecision
    reason: str
    rule_id: Optional[str] = None

    @property
    def denied(self) -> bool:
        return self.decision == PolicyDecision.DENY

class PolicyRule(Protocol):
    rule_id: str

    def evaluate(
        self,
        *,
        phase: ExecutionState,
        task_id: str,
        input_payload: Dict[str, Any],
        output: Any | None,
        context: Dict[str, Any],
    ) -> PolicyResult:
        ...

class PolicyEngine:
    def __init__(self, rules: List[PolicyRule]):
        self._rules = rules

    def evaluate(
        self,
        *,
        phase: ExecutionState,
        task_id: str,
        input_payload: Dict[str, Any],
        output: Any | None,
        context: Dict[str, Any],
    ) -> PolicyResult:
        
        if not self._rules:
            return PolicyResult(
                decision=PolicyDecision.ALLOW,
                reason="No policy rules configured (implicit allow)",
                rule_id=None,
            )

        for rule in self._rules:
            result = rule.evaluate(
                phase=phase,
                task_id=task_id,
                input_payload=input_payload,
                output=output,
                context=context,
            )
            
            if not isinstance(result, PolicyResult):
                raise TypeError(
                    f"Policy rule {getattr(rule, 'rule_id', 'unknown')} returned invalid result: {type(result)}"
                )
            
            if result.denied:
                return result

        return PolicyResult(
            decision=PolicyDecision.ALLOW,
            reason="All policy rules passed",
            rule_id=None,
        )
