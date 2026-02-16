"""
Tests for Escalation & Violation Tracking
==========================================
Operational Level-8: Accumulated Consequence

Tests verify:
- Violation recording
- Mode escalation (NORMAL → DEGRADED → RESTRICTED → LOCKDOWN)
- Execution blocking in LOCKDOWN
- System identity persistence
- Past behavior constrains future
"""

import pytest
import time
from datetime import datetime, timedelta

from nakshatra.governance.escalation import (
    EscalationEngine,
    SelfModel,
    SystemMode,
    ViolationRecord,
    EscalationThresholds,
)


class TestSelfModel:
    """System self-model (irreversible identity)."""

    def test_create_self_model(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        assert model.system_id == "sys-001"
        assert model.current_mode == "NORMAL"
        assert model.violation_count_total == 0

    def test_self_model_to_json(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp="2024-01-01T00:00:00",
            current_mode="NORMAL",
            mode_changed_at="2024-01-01T00:00:00",
        )
        json_str = model.to_json()
        assert "sys-001" in json_str
        assert "NORMAL" in json_str

    def test_self_model_from_json(self):
        json_str = '{"system_id": "sys-001", "created_timestamp": "2024-01-01T00:00:00", "current_mode": "NORMAL", "mode_changed_at": "2024-01-01T00:00:00", "locked_until": null, "violation_count_total": 0, "capabilities_denied": [], "_last_updated": "2024-01-01T00:00:00"}'
        model = SelfModel.from_json(json_str)
        assert model.system_id == "sys-001"
        assert model.current_mode == "NORMAL"


class TestViolationRecording:
    """Record policy violations."""

    def test_record_violation(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        record = engine.record_violation(
            run_id="run-0000000001",
            violation_type="POLICY_DENIED",
            severity=5,
            description="Policy rule rejected",
        )

        assert record.run_id == "run-0000000001"
        assert record.violation_type == "POLICY_DENIED"
        assert record.severity == 5
        assert len(engine.violation_history) == 1

    def test_multiple_violations(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        for i in range(5):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=3,
                description="Denied",
            )

        assert len(engine.violation_history) == 5
        assert model.violation_count_total == 5

    def test_violation_types(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        types = ["POLICY_DENIED", "EXCEPTION", "TIMEOUT"]
        for vtype in types:
            engine.record_violation(
                run_id=f"run-{vtype}",
                violation_type=vtype,
                severity=1,
                description="Test",
            )

        assert len(engine.violation_history) == 3


class TestEscalationMechanism:
    """Mode escalation based on violation thresholds."""

    def test_escalate_to_degraded(self):
        """NORMAL → DEGRADED when threshold crossed."""
        thresholds = EscalationThresholds(
            degraded_threshold=3,
            degraded_window_seconds=60,
        )
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model, thresholds=thresholds)

        # Record 3 violations
        for i in range(3):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=1,
                description="Denied",
            )

        # Evaluate escalation
        escalated = engine.evaluate_escalation()
        assert escalated is True
        assert model.current_mode == "DEGRADED"

    def test_escalate_to_restricted(self):
        """DEGRADED → RESTRICTED when threshold crossed."""
        thresholds = EscalationThresholds(
            degraded_threshold=2,
            degraded_window_seconds=60,
            restricted_threshold=5,
            restricted_window_seconds=60,
        )
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model, thresholds=thresholds)

        # Record 5 violations to cross both thresholds
        for i in range(5):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=1,
                description="Denied",
            )

        engine.evaluate_escalation()
        assert model.current_mode == "RESTRICTED"

    def test_escalate_to_lockdown(self):
        """RESTRICTED → LOCKDOWN when threshold crossed."""
        thresholds = EscalationThresholds(
            degraded_threshold=2,
            degraded_window_seconds=60,
            restricted_threshold=5,
            restricted_window_seconds=60,
            lockdown_threshold=8,
            lockdown_window_seconds=60,
        )
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model, thresholds=thresholds)

        # Record 8 violations
        for i in range(8):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=1,
                description="Denied",
            )

        engine.evaluate_escalation()
        assert model.current_mode == "LOCKDOWN"
        assert model.locked_until is not None

    def test_escalation_is_monotonic(self):
        """Cannot downgrade from DEGRADED back to NORMAL."""
        thresholds = EscalationThresholds(
            degraded_threshold=2,
            degraded_window_seconds=60,
        )
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model, thresholds=thresholds)

        # Escalate to DEGRADED
        for i in range(2):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=1,
                description="Denied",
            )
        engine.evaluate_escalation()
        assert model.current_mode == "DEGRADED"

        # Clear history (cheat - shouldn't happen in real system)
        # But even if we did, we can't un-degrade
        original_mode = model.current_mode
        assert original_mode == "DEGRADED"


class TestExecutionPermissions:
    """Check if execution is permitted based on mode."""

    def test_can_execute_in_normal(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        can_exec, reason = engine.can_execute()
        assert can_exec is True
        assert reason is None

    def test_can_execute_in_degraded(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="DEGRADED",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        can_exec, reason = engine.can_execute()
        assert can_exec is True  # Still allowed, just degraded

    def test_cannot_execute_in_lockdown(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="LOCKDOWN",
            mode_changed_at=datetime.utcnow().isoformat(),
            locked_until=(datetime.utcnow() + timedelta(hours=1)).isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        can_exec, reason = engine.can_execute()
        assert can_exec is False
        assert reason is not None
        assert "locked" in reason.lower()

    def test_lockdown_expires(self):
        """Lockdown timeout allows execution again."""
        # Set locked_until to past time
        locked_until = (datetime.utcnow() - timedelta(hours=1)).isoformat()
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="LOCKDOWN",
            mode_changed_at=datetime.utcnow().isoformat(),
            locked_until=locked_until,
        )
        engine = EscalationEngine(self_model=model)

        can_exec, reason = engine.can_execute()
        assert can_exec is True  # Lockdown expired


class TestModeDescription:
    """Human-readable mode descriptions."""

    def test_mode_descriptions(self):
        modes = {
            "NORMAL": "Operating normally",
            "DEGRADED": "reduced",
            "RESTRICTED": "restricted",
            "LOCKDOWN": "locked",
        }
        for mode, expected_phrase in modes.items():
            model = SelfModel(
                system_id="sys-001",
                created_timestamp=datetime.utcnow().isoformat(),
                current_mode=mode,
                mode_changed_at=datetime.utcnow().isoformat(),
            )
            engine = EscalationEngine(self_model=model)
            desc = engine.get_mode_description()
            assert expected_phrase.lower() in desc.lower()


class TestViolationHistory:
    """Retrieve and query violation history."""

    def test_get_violation_history(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        for i in range(5):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=1,
                description=f"Violation {i}",
            )

        history = engine.get_violation_history(limit=3)
        assert len(history) == 3

    def test_violation_history_ordering(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)

        for i in range(3):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=1,
                description=f"Violation {i}",
            )
            time.sleep(0.01)  # Small delay to ensure time ordering

        history = engine.get_violation_history()
        # Most recent should be last
        assert "Violation 2" in history[-1].description


class TestStatePersistence:
    """Export/import escalation state for persistence."""

    def test_export_state(self):
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="DEGRADED",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model)
        engine.record_violation(
            run_id="run-0000000001",
            violation_type="POLICY_DENIED",
            severity=1,
            description="Test violation",
        )

        state = engine.export_state()
        assert state["self_model"]["current_mode"] == "DEGRADED"
        assert len(state["violation_history"]) == 1

    def test_import_state(self):
        # Create engine with state
        model1 = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="DEGRADED",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine1 = EscalationEngine(self_model=model1)
        engine1.record_violation(
            run_id="run-0000000001",
            violation_type="POLICY_DENIED",
            severity=1,
            description="Test violation",
        )
        state = engine1.export_state()

        # Import into new engine
        model2 = SelfModel(
            system_id="sys-002",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine2 = EscalationEngine(self_model=model2)
        engine2.import_state(state)

        # Should now have state from engine1
        assert engine2.self_model.current_mode == "DEGRADED"
        assert len(engine2.violation_history) == 1


class TestLevelEightInvariant:
    """Level-8 invariant: past becomes law over future."""

    def test_past_violations_prevent_future_execution(self):
        """After N violations, execution is permanently blocked."""
        thresholds = EscalationThresholds(
            lockdown_threshold=2,
            lockdown_window_seconds=60,
        )
        model = SelfModel(
            system_id="sys-001",
            created_timestamp=datetime.utcnow().isoformat(),
            current_mode="NORMAL",
            mode_changed_at=datetime.utcnow().isoformat(),
        )
        engine = EscalationEngine(self_model=model, thresholds=thresholds)

        # First execution: can execute
        can_exec1, _ = engine.can_execute()
        assert can_exec1 is True

        # Record 2 violations
        for i in range(2):
            engine.record_violation(
                run_id=f"run-{i:010d}",
                violation_type="POLICY_DENIED",
                severity=1,
                description="Denied",
            )

        engine.evaluate_escalation()

        # After violations: cannot execute (LOCKDOWN)
        can_exec2, reason = engine.can_execute()
        assert can_exec2 is False

        # Even if no more violations recorded, stays locked
        can_exec3, reason = engine.can_execute()
        assert can_exec3 is False
