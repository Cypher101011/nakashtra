from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Optional
import hashlib

class MemoryType(Enum):
    USER_INPUT = auto()
    SYSTEM_RESPONSE = auto()
    ACTION_RESULT = auto()

@dataclass(frozen=True)
class MemoryTrace:
    """
    An immutable record of an event.
    """
    timestamp: datetime
    mem_type: MemoryType
    content: str
    metadata: dict = field(default_factory=dict)
    run_id: Optional[str] = None  # execution trace identity

    def to_dict(self):
        return {
            "timestamp": self.timestamp.isoformat(),
            "type": self.mem_type.name,
            "content": self.content,
            "metadata": self.metadata,
            "run_id": self.run_id
        }


@dataclass
class MemorySnapshot:
    """
    Level-8: Snapshot of memory state with integrity hash.
    Enables rollback and tamper detection.
    """
    timestamp: datetime
    snapshot_hash: str
    buffer_size: int
    run_id: str
    
    def to_dict(self):
        return {
            "timestamp": self.timestamp.isoformat(),
            "snapshot_hash": self.snapshot_hash,
            "buffer_size": self.buffer_size,
            "run_id": self.run_id
        }


def compute_snapshot_hash(buffer: list) -> str:
    """
    Compute SHA256 hash of memory buffer for integrity verification.
    """
    content = str(buffer).encode('utf-8')
    return hashlib.sha256(content).hexdigest()
