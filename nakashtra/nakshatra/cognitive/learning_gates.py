import hashlib
import json
from dataclasses import dataclass
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from enum import Enum

class LearningPhase(Enum):
    OBSERVATION = "observation"
    INFERENCE = "inference"
    VALIDATION = "validation"
    INTEGRATION = "integration"
    LOCKED = "locked"

@dataclass
class LearningDecision:
    allowed: bool
    phase: LearningPhase
    reason: str
    confidence: float

class SafeLearningGate:
    def __init__(self, max_confidence_threshold: float = 0.85):
        self.max_confidence_threshold = max_confidence_threshold
        self.learning_phase = LearningPhase.OBSERVATION
        self.observations: List[Dict[str, Any]] = []
        self.inferences: List[Dict[str, Any]] = []
        self.violation_count = 0
        self.last_violation_time = None
        self.locked_until = None
    
    def can_learn(self, observation: Dict[str, Any], confidence: float) -> LearningDecision:
        if self.learning_phase == LearningPhase.LOCKED:
            return LearningDecision(
                allowed=False,
                phase=LearningPhase.LOCKED,
                reason="Learning locked due to repeated violations",
                confidence=0.0,
            )
        
        if confidence < 0.5:
            return LearningDecision(
                allowed=False,
                phase=self.learning_phase,
                reason="Confidence below minimum threshold (0.5)",
                confidence=confidence,
            )
        
        if self.learning_phase == LearningPhase.OBSERVATION:
            self.observations.append(observation)
            if len(self.observations) >= 5:
                self.learning_phase = LearningPhase.INFERENCE
            return LearningDecision(
                allowed=True,
                phase=LearningPhase.OBSERVATION,
                reason="Observation recorded",
                confidence=confidence,
            )
        
        elif self.learning_phase == LearningPhase.INFERENCE:
            return LearningDecision(
                allowed=False,
                phase=LearningPhase.INFERENCE,
                reason="In inference phase; learning not allowed",
                confidence=confidence,
            )
        
        elif self.learning_phase == LearningPhase.VALIDATION:
            if confidence >= self.max_confidence_threshold:
                self.learning_phase = LearningPhase.INTEGRATION
                return LearningDecision(
                    allowed=True,
                    phase=LearningPhase.VALIDATION,
                    reason="High-confidence validation; advancing to integration",
                    confidence=confidence,
                )
            else:
                return LearningDecision(
                    allowed=False,
                    phase=LearningPhase.VALIDATION,
                    reason=f"Confidence {confidence} below threshold {self.max_confidence_threshold}",
                    confidence=confidence,
                )
        
        elif self.learning_phase == LearningPhase.INTEGRATION:
            self.inferences.append(observation)
            if len(self.inferences) >= 3:
                self.learning_phase = LearningPhase.OBSERVATION
            return LearningDecision(
                allowed=True,
                phase=LearningPhase.INTEGRATION,
                reason="Integration accepted",
                confidence=confidence,
            )
        
        return LearningDecision(
            allowed=False,
            phase=self.learning_phase,
            reason="Unknown learning phase",
            confidence=confidence,
        )
    
    def record_violation(self):
        self.violation_count += 1
        self.last_violation_time = datetime.now(timezone.utc).isoformat()
        
        if self.violation_count >= 3:
            self.learning_phase = LearningPhase.LOCKED
            self.locked_until = (datetime.now(timezone.utc).timestamp() + 3600).__str__()
    
    def get_status(self) -> Dict[str, Any]:
        return {
            "learning_phase": self.learning_phase.value,
            "observations": len(self.observations),
            "inferences": len(self.inferences),
            "violation_count": self.violation_count,
            "is_locked": self.learning_phase == LearningPhase.LOCKED,
        }
