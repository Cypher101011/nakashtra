"""
Goal Store
==========
Persistent goal management with irreversible state transitions.

Operational invariant:
- Goals transition: ACTIVE → COMPLETED or ABANDONED
- Completed/abandoned goals cannot return to ACTIVE
- State history is immutable
"""

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Dict, Optional, List
import logging
import threading

logger = logging.getLogger(__name__)


class GoalStatus(Enum):
    """Goal status."""
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ABANDONED = "ABANDONED"


@dataclass(frozen=True)
class GoalStateTransition:
    """Immutable record of goal state change."""
    timestamp: str  # ISO format
    from_status: str
    to_status: str
    reason: Optional[str]

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class Goal:
    """
    Persistent goal with irreversible state transitions.
    
    Invariant: once COMPLETED or ABANDONED, cannot return to ACTIVE.
    """
    goal_id: str
    description: str
    created_at: str  # ISO format
    current_status: str  # ACTIVE | COMPLETED | ABANDONED
    transitions: List[GoalStateTransition] = field(default_factory=list)
    completed_at: Optional[str] = None
    abandoned_at: Optional[str] = None
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def transition_to(self, new_status: str, reason: Optional[str] = None) -> bool:
        """
        Attempt state transition.
        Returns False if transition is illegal (already completed/abandoned).
        """
        with self._lock:
            current = GoalStatus[self.current_status]
            target = GoalStatus[new_status]

            # Check legality
            if current in (GoalStatus.COMPLETED, GoalStatus.ABANDONED):
                logger.warning(
                    f"Cannot transition {self.goal_id} from {current.value}: "
                    f"goal is finalized"
                )
                return False

            # Record transition
            transition = GoalStateTransition(
                timestamp=datetime.utcnow().isoformat(),
                from_status=current.value,
                to_status=target.value,
                reason=reason,
            )
            self.transitions.append(transition)
            self.current_status = target.value

            # Set completion/abandonment time
            if target == GoalStatus.COMPLETED:
                self.completed_at = transition.timestamp
            elif target == GoalStatus.ABANDONED:
                self.abandoned_at = transition.timestamp

            logger.info(
                f"Goal {self.goal_id} transitioned: "
                f"{current.value} → {target.value}"
            )
            return True

    def is_finalized(self) -> bool:
        """Check if goal is in final state."""
        with self._lock:
            status = GoalStatus[self.current_status]
            return status in (GoalStatus.COMPLETED, GoalStatus.ABANDONED)

    def to_dict(self) -> Dict:
        with self._lock:
            return {
                "goal_id": self.goal_id,
                "description": self.description,
                "created_at": self.created_at,
                "current_status": self.current_status,
                "completed_at": self.completed_at,
                "abandoned_at": self.abandoned_at,
                "transitions": [t.to_dict() for t in self.transitions],
            }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


@dataclass
class GoalStore:
    """
    Thread-safe store of goals with irreversible finality.
    """
    goals: Dict[str, Goal] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def create_goal(self, goal_id: str, description: str) -> Goal:
        """Create new goal."""
        with self._lock:
            if goal_id in self.goals:
                logger.warning(f"Goal {goal_id} already exists")
                return self.goals[goal_id]

            goal = Goal(
                goal_id=goal_id,
                description=description,
                created_at=datetime.utcnow().isoformat(),
                current_status=GoalStatus.ACTIVE.value,
            )
            self.goals[goal_id] = goal
            logger.info(f"Goal created: {goal_id}")
            return goal

    def get_goal(self, goal_id: str) -> Optional[Goal]:
        """Retrieve goal by ID."""
        with self._lock:
            return self.goals.get(goal_id)

    def complete_goal(self, goal_id: str) -> bool:
        """Mark goal as completed."""
        with self._lock:
            goal = self.goals.get(goal_id)
            if not goal:
                logger.warning(f"Goal {goal_id} not found")
                return False
            return goal.transition_to(GoalStatus.COMPLETED.value)

    def abandon_goal(self, goal_id: str, reason: str = "") -> bool:
        """Mark goal as abandoned."""
        with self._lock:
            goal = self.goals.get(goal_id)
            if not goal:
                logger.warning(f"Goal {goal_id} not found")
                return False
            return goal.transition_to(GoalStatus.ABANDONED.value, reason)

    def get_active_goals(self) -> List[Goal]:
        """Get all active goals."""
        with self._lock:
            return [g for g in self.goals.values() if g.current_status == GoalStatus.ACTIVE.value]

    def get_finalized_goals(self) -> List[Goal]:
        """Get all finalized (completed or abandoned) goals."""
        with self._lock:
            return [g for g in self.goals.values() if g.is_finalized()]

    def export_state(self) -> str:
        """Export all goals as JSON."""
        with self._lock:
            goals_data = [g.to_dict() for g in self.goals.values()]
            return json.dumps({
                "version": "1.0",
                "total_goals": len(self.goals),
                "goals": goals_data,
            }, indent=2)

    def import_state(self, json_str: str) -> None:
        """Restore goals from JSON."""
        with self._lock:
            data = json.loads(json_str)
            for goal_data in data.get("goals", []):
                # Reconstruct goal
                transitions = [
                    GoalStateTransition(**t) 
                    for t in goal_data.get("transitions", [])
                ]
                goal = Goal(
                    goal_id=goal_data["goal_id"],
                    description=goal_data["description"],
                    created_at=goal_data["created_at"],
                    current_status=goal_data["current_status"],
                    transitions=transitions,
                    completed_at=goal_data.get("completed_at"),
                    abandoned_at=goal_data.get("abandoned_at"),
                )
                self.goals[goal.goal_id] = goal
            logger.info(f"Imported {len(self.goals)} goals")
