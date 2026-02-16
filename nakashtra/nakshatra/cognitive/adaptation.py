from dataclasses import dataclass
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
import json
import hashlib

@dataclass
class AdaptationRule:
    rule_id: str
    trigger: str
    action: str
    confidence: float
    applied_count: int = 0
    success_count: int = 0
    created_at: str = None
    
    def get_success_rate(self) -> float:
        if self.applied_count == 0:
            return 0.0
        return self.success_count / self.applied_count
    
    def is_valid(self) -> bool:
        return self.confidence >= 0.7 and self.get_success_rate() >= 0.6

class AdaptationEngine:
    def __init__(self):
        self.rules: Dict[str, AdaptationRule] = {}
        self.rule_history: List[Dict[str, Any]] = []
        self.adaptations_applied: int = 0
    
    def propose_rule(
        self,
        trigger: str,
        action: str,
        confidence: float,
        evidence: Dict[str, Any],
    ) -> AdaptationRule:
        rule_id = hashlib.sha256(
            f"{trigger}:{action}".encode()
        ).hexdigest()[:12]
        
        rule = AdaptationRule(
            rule_id=rule_id,
            trigger=trigger,
            action=action,
            confidence=confidence,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        
        self.rule_history.append({
            "rule_id": rule_id,
            "trigger": trigger,
            "action": action,
            "confidence": confidence,
            "evidence": evidence,
            "timestamp": rule.created_at,
        })
        
        return rule
    
    def accept_rule(self, rule: AdaptationRule) -> bool:
        if rule.confidence < 0.7:
            return False
        
        self.rules[rule.rule_id] = rule
        return True
    
    def apply_rule(self, rule_id: str, success: bool) -> bool:
        if rule_id not in self.rules:
            return False
        
        rule = self.rules[rule_id]
        rule.applied_count += 1
        
        if success:
            rule.success_count += 1
            self.adaptations_applied += 1
        
        if rule.get_success_rate() < 0.5:
            del self.rules[rule_id]
            return False
        
        return True
    
    def get_applicable_rules(self, context: Dict[str, Any]) -> List[AdaptationRule]:
        applicable = []
        
        for rule in self.rules.values():
            if rule.is_valid():
                if self._matches_context(rule.trigger, context):
                    applicable.append(rule)
        
        applicable.sort(
            key=lambda r: r.get_success_rate() * r.confidence,
            reverse=True
        )
        
        return applicable[:3]
    
    def _matches_context(self, trigger: str, context: Dict[str, Any]) -> bool:
        """
        Match trigger against context.
        
        Supports two formats:
        1. Simple colon-separated: "phase:executing" matches context={"phase": "executing"}
        2. Key-value pairs: "phase=executing:level=8" matches context with both keys
        """
        trigger_parts = trigger.split(":")
        
        for part in trigger_parts:
            if "=" in part:
                # Key-value format: "key=value"
                key, value = part.split("=", 1)
                if context.get(key) != value:
                    return False
            else:
                # Simple format: assume first part is key, rest is value
                # e.g., "phase:executing" -> key="phase", value="executing"
                if len(trigger_parts) == 2:
                    key, value = trigger_parts[0], trigger_parts[1]
                    if context.get(key) != value:
                        return False
                    break  # Only process once for simple format
                else:
                    # Invalid format
                    return False
        
        return True
    
    def get_status(self) -> Dict[str, Any]:
        valid_rules = [r for r in self.rules.values() if r.is_valid()]
        
        return {
            "total_rules": len(self.rules),
            "valid_rules": len(valid_rules),
            "adaptations_applied": self.adaptations_applied,
            "avg_success_rate": sum(
                r.get_success_rate() for r in valid_rules
            ) / max(len(valid_rules), 1),
        }
