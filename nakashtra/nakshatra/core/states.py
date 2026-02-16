from enum import Enum, auto

class ExecutionState(Enum):
    IDLE = auto()
    PRE_CHECK = auto()
    EXECUTING = auto()
    POST_COMMIT = auto()

class PhaseViolationError(Exception):
    """Raised when an illegal phase transition or action is attempted."""
    pass

class PolicyViolationError(Exception):
    """Raised when the policy engine denies an action."""
    pass
