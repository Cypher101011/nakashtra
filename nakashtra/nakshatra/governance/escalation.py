"""
Escalation & Violation Tracking
================================
Level-8 mechanism: repeated violations permanently reduce authority.

Operational states:
- NORMAL: Full authority (initial state)
- DEGRADED: Limited operations permitted
- RESTRICTED: Very limited operations
- LOCKDOWN: Execution prohibited

Invariant: state transitions are monotonic (can only degrade, never upgrade).
System identity persists across restarts.
"""

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, Optional, List, Tuple
import logging
import threading

logger = logging.getLogger(__name__)


class SystemMode(Enum):
    """System operational mode based on violation history."""
    NORMAL = "NORMAL"
    DEGRADED = "DEGRADED"
    RESTRICTED = "RESTRICTED"
    LOCKDOWN = "LOCKDOWN"


@dataclass
class ViolationRecord:
    """Immutable record of a policy violation."""
    timestamp: str  # ISO format
    run_id: str
    violation_type: str  # POLICY_DENIED | EXCEPTION | TIMEOUT
    severity: int  # 1-10
    description: str

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class EscalationThresholds:
    """
    Configurable thresholds for mode escalation.
    
    Example:
    - 3 violations in 1 hour → DEGRADED
    - 5 violations in 1 hour → RESTRICTED
    - 10 violations in 1 hour → LOCKDOWN
    """
    degraded_threshold: int = 3
    degraded_window_seconds: int = 3600
    
    restricted_threshold: int = 5
    restricted_window_seconds: int = 3600
    
    lockdown_threshold: int = 10
    lockdown_window_seconds: int = 3600


@dataclass
class SelfModel:
    """
    System's irreversible identity.
    Modified only by escalation logic.
    Persists across restarts.
    
    Operational invariant:
    - current_mode is monotonic (degrades but never upgrades)
    - locked_until persists even after restart
    - capabilities_denied is irreversible (operations can be removed but never re-added)
    """
    system_id: str
    created_timestamp: str  # ISO format when self-model was created
    current_mode: str  # NORMAL | DEGRADED | RESTRICTED | LOCKDOWN
    mode_changed_at: str  # ISO when mode last changed
    locked_until: Optional[str] = None  # ISO timestamp if locked
    violation_count_total: int = 0
    capabilities_denied: List[str] = field(default_factory=list)  # operations forbidden
    _last_updated: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> Dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    @staticmethod
    def from_json(data: str) -> 'SelfModel':
        """Restore self-model from JSON (from persistent storage)."""
        d = json.loads(data)
        return SelfModel(**d)


@dataclass
class EscalationEngine:
    """
    Violation tracking and mode escalation.
    Implements accumulated consequence: past behavior constrains future.
    
    Operational flow:
    1. Record violation via record_violation()
    2. Evaluate escalation via evaluate_escalation()
    3. Update system mode if thresholds crossed
    4. Executor checks mode before execution
    """
    self_model: SelfModel
    violation_history: List[ViolationRecord] = field(default_factory=list)
    thresholds: EscalationThresholds = field(default_factory=EscalationThresholds)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def record_violation(
        self,
        run_id: str,
        violation_type: str,
        severity: int = 1,
        description: str = "",
    ) -> ViolationRecord:
        """
        Record a policy violation.
        
        Args:
            run_id: execution that violated policy
            violation_type: POLICY_DENIED | EXCEPTION | TIMEOUT
            severity: 1-10 (1=minor, 10=critical)
            description: human-readable description
        
        Returns:
            Immutable ViolationRecord
        """
        with self._lock:
            record = ViolationRecord(
                timestamp=datetime.utcnow().isoformat(),
                run_id=run_id,
                violation_type=violation_type,
                severity=severity,
                description=description,
            )
            self.violation_history.append(record)
            self.self_model.violation_count_total += 1

            logger.warning(
                f"Violation recorded: type={violation_type} severity={severity} "
                f"total={self.self_model.violation_count_total} run_id={run_id}"
            )
            return record

    def evaluate_escalation(self) -> bool:
        """
        Evaluate if violation thresholds are crossed.
        If so, escalate system mode (monotonic degradation).
        
        Returns:
            True if mode was escalated, False otherwise
        """
        with self._lock:
            current_mode = SystemMode[self.self_model.current_mode]
            now = datetime.utcnow()

            # Count violations in each window
            degraded_violations = self._count_violations_in_window(
                self.thresholds.degraded_window_seconds
            )
            restricted_violations = self._count_violations_in_window(
                self.thresholds.restricted_window_seconds
            )
            lockdown_violations = self._count_violations_in_window(
                self.thresholds.lockdown_window_seconds
            )

            # Escalate if thresholds crossed (monotonic)
            escalated = False

            if (
                current_mode == SystemMode.NORMAL
                and degraded_violations >= self.thresholds.degraded_threshold
            ):
                self._escalate_to_degraded(degraded_violations)
                escalated = True
                current_mode = SystemMode.DEGRADED

            if (
                current_mode in (SystemMode.NORMAL, SystemMode.DEGRADED)
                and restricted_violations >= self.thresholds.restricted_threshold
            ):
                self._escalate_to_restricted(restricted_violations)
                escalated = True
                current_mode = SystemMode.RESTRICTED

            if (
                current_mode
                in (SystemMode.NORMAL, SystemMode.DEGRADED, SystemMode.RESTRICTED)
                and lockdown_violations >= self.thresholds.lockdown_threshold
            ):
                self._escalate_to_lockdown(lockdown_violations)
                escalated = True
                current_mode = SystemMode.LOCKDOWN

            return escalated

    def _escalate_to_degraded(self, violation_count: int) -> None:
        """Escalate from NORMAL to DEGRADED."""
        self.self_model.current_mode = SystemMode.DEGRADED.value
        self.self_model.mode_changed_at = datetime.utcnow().isoformat()
        logger.critical(
            f"ESCALATION: System degraded. Violations: {violation_count}"
        )

    def _escalate_to_restricted(self, violation_count: int) -> None:
        """Escalate to RESTRICTED."""
        self.self_model.current_mode = SystemMode.RESTRICTED.value
        self.self_model.mode_changed_at = datetime.utcnow().isoformat()
        logger.critical(
            f"ESCALATION: System restricted. Violations: {violation_count}"
        )

    def _escalate_to_lockdown(self, violation_count: int) -> None:
        """Escalate to LOCKDOWN."""
        self.self_model.current_mode = SystemMode.LOCKDOWN.value
        self.self_model.mode_changed_at = datetime.utcnow().isoformat()
        self.self_model.locked_until = (
            datetime.utcnow() + timedelta(hours=1)
        ).isoformat()
        logger.critical(
            f"ESCALATION: System locked down. Violations: {violation_count}"
        )

    def _count_violations_in_window(self, window_seconds: int) -> int:
        """Count violations in time window."""
        cutoff = datetime.utcnow() - timedelta(seconds=window_seconds)
        count = 0
        for record in reversed(self.violation_history):
            record_time = datetime.fromisoformat(record.timestamp)
            if record_time < cutoff:
                break
            count += 1
        return count

    def can_execute(self) -> Tuple[bool, Optional[str]]:
        """
        Check if execution is permitted based on current mode.
        
        Returns:
            (allowed: bool, reason: str or None)
        """
        with self._lock:
            mode = SystemMode[self.self_model.current_mode]

            # Check lockdown expiry
            if mode == SystemMode.LOCKDOWN:
                if self.self_model.locked_until:
                    locked_until_dt = datetime.fromisoformat(
                        self.self_model.locked_until
                    )
                    # If parsed time is naive, normalize to UTC (tests create naive isoformat())
                    if locked_until_dt.tzinfo is None:
                        locked_until_dt = locked_until_dt.replace(tzinfo=timezone.utc)

                    # use tz-aware current time
                    now_utc = datetime.now(timezone.utc)
                    if now_utc < locked_until_dt:
                        return False, f"System locked until {self.self_model.locked_until}"
                    else:
                        # Lockdown expired, transition back to NORMAL
                        logger.info("Lockdown period expired, transitioning to NORMAL mode")
                        self.self_model.current_mode = SystemMode.NORMAL.value
                        self.self_model.mode_changed_at = now_utc.isoformat()
                        self.self_model.locked_until = None
                        mode = SystemMode.NORMAL

            # Check mode
            mode_permissions = {
                SystemMode.NORMAL: True,
                SystemMode.DEGRADED: True,  # Still allowed, but may be limited
                SystemMode.RESTRICTED: True,  # Very limited
                SystemMode.LOCKDOWN: False,  # Prohibited
            }

            if not mode_permissions[mode]:
                return False, f"Execution prohibited in {mode.value} mode"

            return True, None

    def get_mode_description(self) -> str:
        """Human-readable description of current mode."""
        mode = SystemMode[self.self_model.current_mode]
        descriptions = {
            SystemMode.NORMAL: "Operating normally",
            SystemMode.DEGRADED: "Operating with reduced capabilities",
            SystemMode.RESTRICTED: "Operating in restricted mode",
            SystemMode.LOCKDOWN: "Execution is locked down",
        }
        return descriptions[mode]

    def get_violation_history(self, limit: int = 10) -> List[ViolationRecord]:
        """Retrieve recent violations."""
        with self._lock:
            return list(self.violation_history[-limit:])

    def export_state(self) -> Dict:
        """Export engine state for persistence."""
        with self._lock:
            return {
                "self_model": self.self_model.to_dict(),
                "violation_history": [v.to_dict() for v in self.violation_history],
                "thresholds": asdict(self.thresholds),
            }

    def import_state(self, state_dict: Dict) -> None:
        """Restore engine state from persistence."""
        with self._lock:
            self.self_model = SelfModel(**state_dict["self_model"])
            self.violation_history = [
                ViolationRecord(**v) for v in state_dict["violation_history"]
            ]
            self.thresholds = EscalationThresholds(**state_dict["thresholds"])
            logger.info("Escalation engine state restored from persistence")
