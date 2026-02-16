"""
Level-8 Memory Authority: Staged Memory Context with Rollback Support

This module provides transactional semantics for memory writes:
- Write staging during EXECUTING phase
- Atomic commit during POST_COMMIT
- Rollback on policy denial or failure
- Snapshot hashing for integrity verification
- Causal tracing (run_id, parent_hash)
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timezone
import hashlib
import uuid
import logging

from nakshatra.memory.models import MemoryTrace, MemoryType, MemorySnapshot, compute_snapshot_hash

logger = logging.getLogger(__name__)


@dataclass
class StagedWrite:
    """
    A staged write operation that has not yet been committed.
    """
    role: str
    content: str
    timestamp: datetime
    write_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "write_id": self.write_id,
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class CommitLog:
    """
    Level-8: Immutable record of a memory commit.
    Enables audit trail and causal tracing.
    """
    run_id: str
    timestamp: datetime
    writes_count: int
    previous_hash: Optional[str]
    current_hash: str
    policy_verdict: str = "APPROVED"  # APPROVED or DENIED
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "timestamp": self.timestamp.isoformat(),
            "writes_count": self.writes_count,
            "previous_hash": self.previous_hash,
            "current_hash": self.current_hash,
            "policy_verdict": self.policy_verdict
        }


class StagedMemoryContext:
    """
    Level-8 Memory Context with transactional staging and rollback.
    
    Workflow:
    1. PRE_CHECK: read from committed buffer
    2. EXECUTING: writes go to stage (NOT committed)
    3. POST_COMMIT: policy evaluates, then COMMIT or ROLLBACK
    
    This ensures that if policy denies, no writes reach persistent state.
    """
    
    def __init__(self, run_id: Optional[str] = None):
        self.run_id = run_id or str(uuid.uuid4())
        
        # Committed memory (authoritative)
        self._committed_buffer: List[Dict[str, str]] = []
        
        # Write staging area (transient during EXECUTING)
        self._staged_writes: List[StagedWrite] = []
        
        # Snapshot history for integrity verification
        self._snapshots: List[MemorySnapshot] = []
        
        # Audit log of all commits
        self._commit_log: List[CommitLog] = []
        
        # Freeze state for phase enforcement
        self._is_frozen: bool = False
        
        # Current state hash (for causal tracing)
        self._current_hash: Optional[str] = self._compute_hash()
        
        logger.info(f"StagedMemoryContext initialized with run_id={self.run_id}")

    @property
    def is_frozen(self) -> bool:
        """Public read-only access to freeze state."""
        return self._is_frozen

    @property
    def staged_count(self) -> int:
        """Level-8: Number of pending writes in stage (mandatory for executor)."""
        return len(self._staged_writes)

    def freeze(self):
        """
        Lock committed buffer and open write staging area.
        Called at PRE_CHECK → EXECUTING transition.
        """
        self._is_frozen = True
        # Clear any previous stage
        self._staged_writes = []
        logger.debug(f"Memory frozen for execution phase (run_id={self.run_id})")

    def unfreeze(self):
        """
        Unlock committed buffer.
        Called at EXECUTING → POST_COMMIT transition.
        NOTE: Staged writes remain accessible for commit/rollback decision.
        """
        self._is_frozen = False
        logger.debug(f"Memory unfrozen for POST_COMMIT phase (run_id={self.run_id})")

    def append_staged(self, role: str, content: str) -> StagedWrite:
        """
        Stage a write during EXECUTING phase.
        These writes are NOT yet committed.
        
        Raises RuntimeError if not in frozen state.
        """
        if not self._is_frozen:
            raise RuntimeError(
                "Memory Violation: Can only stage writes during frozen state (EXECUTING phase)"
            )
        
        write = StagedWrite(role=role, content=content, timestamp=datetime.now())
        self._staged_writes.append(write)
        logger.debug(f"Staged write: role={role}, write_id={write.write_id}")
        return write
    
    def stage_write(self, role: str, content: str) -> StagedWrite:
        """
        Alias for append_staged for backward compatibility.
        Required by Executor validation.
        """
        return self.append_staged(role, content)

    def commit(self, policy_verdict: str = "APPROVED") -> Tuple[str, int]:
        """
        Commit staged writes to persistent buffer.
        Called during POST_COMMIT if policy approves.
        
        Returns:
            (new_hash, writes_count) for audit trail
        """
        if self._is_frozen:
            raise RuntimeError("Cannot commit while memory is frozen")
        
        writes_count = len(self._staged_writes)
        
        # Convert staged writes to committed entries
        for write in self._staged_writes:
            entry = {
                "role": write.role,
                "content": write.content,
                "write_id": write.write_id,
                "timestamp": write.timestamp.isoformat()
            }
            self._committed_buffer.append(entry)
        
        # Compute new hash
        new_hash = self._compute_hash()
        
        # Record commit in audit log
        commit_record = CommitLog(
            run_id=self.run_id,
            timestamp=datetime.now(),
            writes_count=writes_count,
            previous_hash=self._current_hash,
            current_hash=new_hash,
            policy_verdict=policy_verdict
        )
        self._commit_log.append(commit_record)
        
        # Update state
        self._current_hash = new_hash
        self._staged_writes = []
        
        hash_preview = new_hash[:8] if new_hash else "None"
        logger.info(
            f"Memory committed: {writes_count} writes, new_hash={hash_preview}... "
            f"(run_id={self.run_id})"
        )
        
        return new_hash, writes_count

    def rollback(self, reason: str = "Policy Denial") -> int:
        """
        Discard all staged writes and revert to last committed state.
        Called during POST_COMMIT if policy denies.
        
        Returns:
            number of writes discarded
        """
        if self._is_frozen:
            raise RuntimeError("Cannot rollback while memory is frozen")
        
        discarded_count = len(self._staged_writes)
        self._staged_writes = []
        
        # Record failed commit attempt in audit log
        commit_record = CommitLog(
            run_id=self.run_id,
            timestamp=datetime.now(),
            writes_count=0,
            previous_hash=self._current_hash,
            current_hash=self._current_hash,  # No change
            policy_verdict="DENIED"
        )
        self._commit_log.append(commit_record)
        
        logger.warning(
            f"Memory rolled back: {discarded_count} writes discarded due to {reason} "
            f"(run_id={self.run_id})"
        )
        
        return discarded_count

    def get_committed_history(self) -> List[Dict[str, Any]]:
        """
        Returns a copy of the committed (authoritative) memory buffer.
        Safe to call in all phases.
        """
        return list(self._committed_buffer)

    def get_staged_writes(self) -> List[Dict[str, Any]]:
        """
        Returns a copy of pending staged writes.
        Used by policy engine to evaluate impact before commit.
        """
        return [w.to_dict() for w in self._staged_writes]

    def snapshot(self) -> MemorySnapshot:
        """
        Create a hashable snapshot of current committed state.
        Used for integrity verification and versioning.
        """
        buf_size = len(self._committed_buffer)
        # Level-8: Empty buffer produces None snapshot hash (not empty string)
        snapshot_hash = self._current_hash if buf_size > 0 else None
        
        snap = MemorySnapshot(
            timestamp=datetime.now(timezone.utc).isoformat(),
            snapshot_hash=snapshot_hash,
            buffer_size=buf_size,
            run_id=self.run_id
        )
        self._snapshots.append(snap)
        return snap

    def get_audit_log(self) -> List[Dict[str, Any]]:
        """
        Returns complete audit trail of all commits/denials.
        Level-8 traceability requirement.
        """
        return [log.to_dict() for log in self._commit_log]

    def _compute_hash(self) -> Optional[str]:
        """
        Compute SHA256 hash of current committed buffer.
        Used for integrity verification.
        """
        if not self._committed_buffer:
            return None
        return compute_snapshot_hash(self._committed_buffer)
    
    def get_current_hash(self) -> Optional[str]:
        """
        Public accessor for current committed buffer hash.
        Required by Executor for audit trail.
        """
        return self._current_hash
    
    def get_staged_hash(self) -> str:
        """
        Compute hash of staged writes for audit trail.
        Required by Executor.
        """
        if not self._staged_writes:
            return ""
        staged_data = [w.to_dict() for w in self._staged_writes]
        return compute_snapshot_hash(staged_data)

    def reset(self):
        """
        Clear all memory and audit logs.
        Use with caution—this is destructive.
        """
        self._committed_buffer = []
        self._staged_writes = []
        self._snapshots = []
        self._commit_log = []
        self._is_frozen = False
        self._current_hash = None
        logger.info(f"StagedMemoryContext reset (run_id={self.run_id})")


# Backward-compatible singleton for existing code
class SessionContext:
    """
    Level-6 backward-compatible wrapper.
    Delegates to StagedMemoryContext for real implementation.
    """
    def __init__(self):
        self._context = StagedMemoryContext()

    @property
    def is_frozen(self) -> bool:
        return self._context.is_frozen

    def freeze(self):
        self._context.freeze()

    def unfreeze(self):
        self._context.unfreeze()

    def append(self, role: str, content: str):
        """
        Wrapper for backward compatibility.
        If frozen (EXECUTING phase), stages the write.
        If not frozen, raises error (PRE_CHECK/POST_COMMIT must not write).
        """
        if self._context.is_frozen:
            self._context.append_staged(role, content)
        else:
            raise RuntimeError("Memory Violation: Attempted to write outside of EXECUTING phase.")

    def get_history(self) -> List[Dict[str, str]]:
        """Returns committed history."""
        return self._context.get_committed_history()

    def reset(self):
        self._context.reset()


# Global singleton for existing code
session = SessionContext()
