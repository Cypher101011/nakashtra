from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any

@dataclass(frozen=True)
class ExecutionResult:
    """
    The canonical output of the Runtime layer.
    """
    success: bool
    allowed: bool
    reason: str
    
    # Audit Trail
    executed_steps: List[int] = field(default_factory=list)
    blocked_steps: List[int] = field(default_factory=list)
    
    # Phase 2: Telemetry & Artifacts (These were missing!)
    exit_code: Optional[int] = None
    stdout: Optional[str] = None
    stderr: Optional[str] = None
    duration_ms: Optional[float] = None
    
    # Extended metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
