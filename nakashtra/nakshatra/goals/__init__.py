"""
Goal Finality Module
====================
Persistent goals with irreversible state transitions.
Completed or abandoned goals cannot be silently reactivated.
"""

from nakshatra.goals.goal_store import GoalStore, Goal, GoalStatus

__all__ = ['GoalStore', 'Goal', 'GoalStatus']
