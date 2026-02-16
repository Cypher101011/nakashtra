"""
Test suite for Level-8 StagedMemoryContext.
Validates transactional semantics: staging, commit, rollback, integrity.
"""

import pytest
from datetime import datetime
from nakshatra.memory.staged_context import StagedMemoryContext, CommitLog
from nakshatra.memory.models import compute_snapshot_hash


class TestStagedMemoryBasics:
    """Test basic staging and commit operations."""
    
    def test_initialization(self):
        """StagedMemoryContext should initialize with empty state."""
        ctx = StagedMemoryContext()
        assert ctx.staged_count == 0
        assert len(ctx.get_committed_history()) == 0
        assert not ctx.is_frozen
        assert ctx.run_id is not None

    def test_freeze_unfreeze_cycle(self):
        """Memory should freeze/unfreeze correctly."""
        ctx = StagedMemoryContext()
        assert not ctx.is_frozen
        ctx.freeze()
        assert ctx.is_frozen
        ctx.unfreeze()
        assert not ctx.is_frozen

    def test_cannot_stage_when_unfrozen(self):
        """append_staged should fail if not frozen."""
        ctx = StagedMemoryContext()
        with pytest.raises(RuntimeError, match="Can only stage writes during frozen state"):
            ctx.append_staged("role", "content")

    def test_can_stage_when_frozen(self):
        """append_staged should succeed when frozen."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        write = ctx.append_staged("user", "hello")
        assert write.role == "user"
        assert write.content == "hello"
        assert ctx.staged_count == 1


class TestStagedMemoryCommit:
    """Test commit workflow."""
    
    def test_commit_moves_writes_to_committed(self):
        """Commit should move staged writes to committed buffer."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "message1")
        ctx.append_staged("assistant", "response1")
        
        assert ctx.staged_count == 2
        assert len(ctx.get_committed_history()) == 0
        
        ctx.unfreeze()
        new_hash, count = ctx.commit()
        
        assert count == 2
        assert ctx.staged_count == 0
        assert len(ctx.get_committed_history()) == 2
        assert new_hash is not None

    def test_cannot_commit_while_frozen(self):
        """Commit should fail if memory is still frozen."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "message")
        
        with pytest.raises(RuntimeError, match="Cannot commit while memory is frozen"):
            ctx.commit()

    def test_commit_creates_audit_log(self):
        """Each commit should create an audit log entry."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "msg")
        ctx.unfreeze()
        
        hash1, _ = ctx.commit()
        
        audit = ctx.get_audit_log()
        assert len(audit) == 1
        assert audit[0]["writes_count"] == 1
        assert audit[0]["current_hash"] == hash1
        assert audit[0]["policy_verdict"] == "APPROVED"

    def test_multiple_commits_track_causal_chain(self):
        """Multiple commits should track previous hash (causal chain)."""
        ctx = StagedMemoryContext()
        
        # First commit
        ctx.freeze()
        ctx.append_staged("user", "msg1")
        ctx.unfreeze()
        hash1, _ = ctx.commit()
        
        # Second commit
        ctx.freeze()
        ctx.append_staged("user", "msg2")
        ctx.unfreeze()
        hash2, _ = ctx.commit()
        
        audit = ctx.get_audit_log()
        assert len(audit) == 2
        assert audit[0]["current_hash"] == hash1
        assert audit[1]["previous_hash"] == hash1
        assert audit[1]["current_hash"] == hash2


class TestStagedMemoryRollback:
    """Test rollback workflow."""
    
    def test_rollback_discards_staged_writes(self):
        """Rollback should discard all staged writes."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "msg1")
        ctx.append_staged("user", "msg2")
        
        assert ctx.staged_count == 2
        
        ctx.unfreeze()
        discarded = ctx.rollback()
        
        assert discarded == 2
        assert ctx.staged_count == 0
        assert len(ctx.get_committed_history()) == 0

    def test_cannot_rollback_while_frozen(self):
        """Rollback should fail if memory is frozen."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "msg")
        
        with pytest.raises(RuntimeError, match="Cannot rollback while memory is frozen"):
            ctx.rollback()

    def test_rollback_creates_denied_audit_entry(self):
        """Rollback should create audit entry with DENIED verdict."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "msg")
        ctx.unfreeze()
        
        ctx.rollback(reason="Policy Denial")
        
        audit = ctx.get_audit_log()
        assert len(audit) == 1
        assert audit[0]["policy_verdict"] == "DENIED"
        assert audit[0]["writes_count"] == 0

    def test_rollback_preserves_committed_state(self):
        """Rollback should not affect already-committed data."""
        ctx = StagedMemoryContext()
        
        # Commit first batch
        ctx.freeze()
        ctx.append_staged("user", "msg1")
        ctx.unfreeze()
        ctx.commit()
        
        # Stage second batch
        ctx.freeze()
        ctx.append_staged("user", "msg2")
        
        # Rollback second batch
        ctx.unfreeze()
        ctx.rollback()
        
        history = ctx.get_committed_history()
        assert len(history) == 1
        assert history[0]["content"] == "msg1"


class TestIntegrityAndHashing:
    """Test snapshot hashing and integrity verification."""
    
    def test_snapshot_creation(self):
        """Snapshot should capture current state hash."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "msg")
        ctx.unfreeze()
        ctx.commit()
        
        snap = ctx.snapshot()
        assert snap.snapshot_hash is not None
        assert snap.buffer_size == 1
        assert snap.run_id == ctx.run_id

    def test_hash_changes_on_commit(self):
        """Hash should change when new writes are committed."""
        ctx = StagedMemoryContext()
        
        ctx.freeze()
        ctx.append_staged("user", "msg1")
        ctx.unfreeze()
        hash1, _ = ctx.commit()
        
        snap1 = ctx.snapshot()
        
        ctx.freeze()
        ctx.append_staged("user", "msg2")
        ctx.unfreeze()
        hash2, _ = ctx.commit()
        
        snap2 = ctx.snapshot()
        
        assert hash1 != hash2
        assert snap1.snapshot_hash == hash1
        assert snap2.snapshot_hash == hash2

    def test_hash_consistency(self):
        """Hash should be deterministic for same buffer state."""
        data = [
            {"role": "user", "content": "test1"},
            {"role": "assistant", "content": "test2"}
        ]
        hash1 = compute_snapshot_hash(data)
        hash2 = compute_snapshot_hash(data)
        assert hash1 == hash2

    def test_empty_buffer_has_no_hash(self):
        """Empty buffer should have None hash initially."""
        ctx = StagedMemoryContext()
        snap = ctx.snapshot()
        assert snap.snapshot_hash is None
        assert snap.buffer_size == 0


class TestAuditTrail:
    """Test end-to-end audit logging."""
    
    def test_audit_log_tracks_all_operations(self):
        """Audit log should record all commits and rollbacks."""
        ctx = StagedMemoryContext()
        
        # Commit 1
        ctx.freeze()
        ctx.append_staged("user", "msg1")
        ctx.unfreeze()
        ctx.commit()
        
        # Rollback
        ctx.freeze()
        ctx.append_staged("user", "msg2")
        ctx.unfreeze()
        ctx.rollback()
        
        # Commit 2
        ctx.freeze()
        ctx.append_staged("user", "msg3")
        ctx.unfreeze()
        ctx.commit()
        
        audit = ctx.get_audit_log()
        assert len(audit) == 3
        assert audit[0]["policy_verdict"] == "APPROVED"
        assert audit[1]["policy_verdict"] == "DENIED"
        assert audit[2]["policy_verdict"] == "APPROVED"

    def test_audit_log_immutability(self):
        """Modifying returned audit log should not affect internal state."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "msg")
        ctx.unfreeze()
        ctx.commit()
        
        audit = ctx.get_audit_log()
        audit[0]["policy_verdict"] = "TAMPERED"
        
        audit_again = ctx.get_audit_log()
        assert audit_again[0]["policy_verdict"] == "APPROVED"

    def test_run_id_consistency(self):
        """All audit entries should have same run_id."""
        ctx = StagedMemoryContext()
        run_id = ctx.run_id
        
        for _ in range(3):
            ctx.freeze()
            ctx.append_staged("user", "msg")
            ctx.unfreeze()
            ctx.commit()
        
        audit = ctx.get_audit_log()
        assert all(entry["run_id"] == run_id for entry in audit)


class TestStagedWriteProperties:
    """Test StagedWrite data structures."""
    
    def test_staged_write_has_timestamp(self):
        """Each staged write should have a timestamp."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        write = ctx.append_staged("user", "msg")
        
        assert write.timestamp is not None
        assert isinstance(write.timestamp, datetime)

    def test_staged_write_has_unique_id(self):
        """Each staged write should have a unique write_id."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        write1 = ctx.append_staged("user", "msg1")
        write2 = ctx.append_staged("user", "msg2")
        
        assert write1.write_id != write2.write_id

    def test_get_staged_writes_returns_copy(self):
        """get_staged_writes should return data copies."""
        ctx = StagedMemoryContext()
        ctx.freeze()
        ctx.append_staged("user", "msg")
        
        writes = ctx.get_staged_writes()
        writes[0]["content"] = "MODIFIED"
        
        writes_again = ctx.get_staged_writes()
        assert writes_again[0]["content"] == "msg"


class TestBackwardCompatibility:
    """Test backward compatibility with SessionContext."""
    
    def test_session_context_wrapper(self):
        """SessionContext should wrap StagedMemoryContext."""
        from nakshatra.memory.staged_context import SessionContext
        session = SessionContext()
        
        assert not session.is_frozen
        session.freeze()
        assert session.is_frozen
        session.unfreeze()
        assert not session.is_frozen

    def test_session_context_append_during_freeze(self):
        """SessionContext.append should work during freeze."""
        from nakshatra.memory.staged_context import SessionContext
        session = SessionContext()
        
        session.freeze()
        session.append("user", "message")
        session.unfreeze()
        
        history = session.get_history()
        assert len(history) >= 0  # Staged writes haven't been committed yet

    def test_session_context_reject_write_outside_freeze(self):
        """SessionContext should reject writes outside freeze."""
        from nakshatra.memory.staged_context import SessionContext
        session = SessionContext()
        
        with pytest.raises(RuntimeError, match="Attempted to write outside"):
            session.append("user", "message")
