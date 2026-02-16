"""
Temporal Ledger
===============
Append-only, hash-chained ledger for monotonic time authority.

Operational invariant:
- History is append-only (no mutations)
- Each entry is cryptographically linked to previous
- Run IDs are monotonic and never reused
- Tamper detection via hash verification

Level-7+ mechanism: provides "when" and "order" authority.
"""

import hashlib
import json
import threading
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
import logging

logger = logging.getLogger(__name__)


class PolicyOutcome(Enum):
    """Policy decision outcomes that get sealed into ledger."""
    APPROVED = "APPROVED"
    DENIED = "DENIED"
    DEGRADED = "DEGRADED"
    ESCALATED = "ESCALATED"


class CognitiveEventType(Enum):
    """
    Cognitive layer event types for ledger backpointers.
    
    Organized by phase:
    - Base: Intent management
    - Phase 1: Reasoning
    - Phase 2: Counterfactuals & Sandbox  
    - Phase 3: Evolution (Mutation & Fitness)
    - Phase 4: Promotion
    - Phase 5: Adaptation
    """
    # Base cognitive events
    INTENT_INDEX_ADD = "INTENT_INDEX_ADD"
    INTENT_RECALL = "INTENT_RECALL"
    INTENT_DECAY = "INTENT_DECAY"
    LEARNING_GATE_LOCK = "LEARNING_GATE_LOCK"
    ADAPTATION_APPLIED = "ADAPTATION_APPLIED"
    FORGET_MARK = "FORGET_MARK"
    FORGET_HARD_DELETE = "FORGET_HARD_DELETE"
    
    # Phase 1: Reasoning primitives
    REASONING_PROPOSAL = "REASONING_PROPOSAL"
    RULE_ADDED = "RULE_ADDED"
    RULE_REMOVED = "RULE_REMOVED"
    CONCEPT_EXTRACTED = "CONCEPT_EXTRACTED"
    
    # Phase 2: Counterfactuals & Sandbox
    COUNTERFACTUAL_RUN = "COUNTERFACTUAL_RUN"
    SANDBOX_RUN = "SANDBOX_RUN"
    SNAPSHOT_CREATED = "SNAPSHOT_CREATED"
    
    # Phase 3: Evolution (Mutation & Fitness)
    MUTATION_PROPOSAL = "MUTATION_PROPOSAL"
    FITNESS_REPORT = "FITNESS_REPORT"
    
    # Phase 4: Promotion pipeline
    PROMOTION_PROPOSAL = "PROMOTION_PROPOSAL"
    PROMOTION_APPROVED = "PROMOTION_APPROVED"
    PROMOTION_COMMIT = "PROMOTION_COMMIT"
    PROMOTION_ROLLBACK = "PROMOTION_ROLLBACK"
    
    # Phase 5: Adaptation loop
    ADAPTATION_DECISION = "ADAPTATION_DECISION"
    WEIGHT_UPDATE = "WEIGHT_UPDATE"
    FEEDBACK_RECORDED = "FEEDBACK_RECORDED"


@dataclass(frozen=True)
class LedgerEntry:
    """
    Immutable ledger entry.
    
    Operational fields:
    - run_id: monotonic, never reused
    - sequence: entry number in ledger
    - timestamp: UTC when entry was sealed
    - prev_hash: cryptographic link to previous entry
    - executor_state_hash: hash of executor state at seal time
    - policy_outcome: PRE_CHECK and POST_COMMIT policy verdicts
    - memory_diff_hash: hash of staged memory changes
    - commit_hash: hash of committed state
    
    Invariant: no field is mutable; entry is canonical once sealed.
    """
    run_id: str
    sequence: int
    timestamp: str  # ISO format
    prev_hash: str  # link to previous entry
    executor_state_hash: str  # hash of executor state
    policy_outcome: str  # APPROVED | DENIED | DEGRADED | ESCALATED
    memory_diff_hash: str  # hash of staged writes
    commit_hash: str  # final committed state hash
    input_hash: Optional[str] = None  # hash of input payload
    exception: Optional[str] = None  # if execution failed
    sealed_by: str = "executor"  # authority that sealed this

    def to_dict(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dict."""
        return asdict(self)

    def verify_chain_link(self, prev_entry: Optional['LedgerEntry']) -> bool:
        """Verify this entry is correctly linked to previous."""
        if prev_entry is None:
            # First entry should link to empty string
            return self.prev_hash == hashlib.sha256(b'').hexdigest()
        
        # Compute hash of previous entry
        prev_dict = asdict(prev_entry)
        prev_json = json.dumps(prev_dict, sort_keys=True)
        expected_hash = hashlib.sha256(prev_json.encode()).hexdigest()
        
        return self.prev_hash == expected_hash

    def compute_hash(self) -> str:
        """Compute cryptographic hash of this entry."""
        entry_dict = asdict(self)
        entry_json = json.dumps(entry_dict, sort_keys=True)
        return hashlib.sha256(entry_json.encode()).hexdigest()


@dataclass
class TemporalLedger:
    """
    Monotonic, append-only ledger with hash-chain integrity.
    
    Operational guarantees:
    - RunID allocation: monotonic counter (never reused)
    - Entries: immutable, cryptographically linked
    - History: tamper-detectable (hash chain validation)
    - Order: provable via sequence numbers
    
    This is the Temporal Authority pillar for Level-7+.
    """
    entries: List[LedgerEntry] = field(default_factory=list)
    run_counter: int = field(default=0)  # monotonic
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False)

    def allocate_run_id(self) -> str:
        """
        Allocate next monotonic run ID.
        Never reused, globally ordered.
        """
        with self._lock:
            self.run_counter += 1
            run_id = f"run-{self.run_counter:010d}"
            logger.debug(f"Allocated run_id: {run_id}")
            return run_id

    def seal_entry(
        self,
        run_id: str,
        executor_state_hash: str,
        policy_outcome: PolicyOutcome,
        memory_diff_hash: str,
        commit_hash: str,
        input_hash: Optional[str] = None,
        exception: Optional[str] = None,
    ) -> LedgerEntry:
        """
        Seal and append an execution entry to ledger.
        
        Operational invariant:
        - Entry is immutable once sealed
        - Chain link is verified before append
        - Sequence is assigned atomically
        
        Args:
            run_id: execution identity
            executor_state_hash: state digest at seal time
            policy_outcome: APPROVED|DENIED|DEGRADED|ESCALATED
            memory_diff_hash: hash of staged writes
            commit_hash: hash of final committed state
            input_hash: optional hash of input payload
            exception: if execution failed, exception message
        
        Returns:
            Immutable LedgerEntry sealed into chain
        """
        with self._lock:
            # Compute previous hash
            if self.entries:
                prev_entry = self.entries[-1]
                prev_json = json.dumps(asdict(prev_entry), sort_keys=True)
                prev_hash = hashlib.sha256(prev_json.encode()).hexdigest()
            else:
                # First entry: link to empty
                prev_hash = hashlib.sha256(b'').hexdigest()

            # Create new entry
            entry = LedgerEntry(
                run_id=run_id,
                sequence=len(self.entries),
                timestamp=datetime.utcnow().isoformat(),
                prev_hash=prev_hash,
                executor_state_hash=executor_state_hash,
                policy_outcome=policy_outcome.value,
                memory_diff_hash=memory_diff_hash,
                commit_hash=commit_hash,
                input_hash=input_hash,
                exception=exception,
                sealed_by="executor",
            )

            # Verify chain link before append
            prev = self.entries[-1] if self.entries else None
            if not entry.verify_chain_link(prev):
                logger.error(f"Chain link verification failed for {run_id}")
                raise RuntimeError(f"Ledger chain integrity violation for {run_id}")

            # Append (atomic)
            self.entries.append(entry)
            logger.info(
                f"Ledger entry sealed: seq={entry.sequence} "
                f"run_id={run_id} outcome={policy_outcome.value}"
            )
            return entry

    def verify_chain_integrity(self) -> bool:
        """
        Verify entire ledger chain is tamper-free.
        
        Returns True if all entries are correctly linked.
        Operational invariant: called by policy engine on startup.
        """
        if not self.entries:
            return True

        # First entry must link to empty
        first = self.entries[0]
        if first.prev_hash != hashlib.sha256(b'').hexdigest():
            logger.error("First ledger entry prev_hash is invalid")
            return False

        # Each entry links to previous
        for i in range(1, len(self.entries)):
            prev_entry = self.entries[i - 1]
            curr_entry = self.entries[i]

            if not curr_entry.verify_chain_link(prev_entry):
                logger.error(f"Chain link broken at entry {i}")
                return False

        logger.info(f"Ledger chain integrity verified: {len(self.entries)} entries")
        return True

    def get_history(self, run_id: Optional[str] = None) -> List[LedgerEntry]:
        """
        Retrieve ledger history.
        
        Args:
            run_id: if provided, filter by run_id
        
        Returns:
            List of LedgerEntry (immutable)
        """
        with self._lock:
            if run_id:
                return [e for e in self.entries if e.run_id == run_id]
            return list(self.entries)

    def get_entry_by_sequence(self, seq: int) -> Optional[LedgerEntry]:
        """Retrieve entry by sequence number."""
        with self._lock:
            if 0 <= seq < len(self.entries):
                return self.entries[seq]
            return None

    def count_violations_in_window(
        self, 
        window_seconds: int,
        outcome_filter: PolicyOutcome = PolicyOutcome.DENIED
    ) -> int:
        """
        Count policy violations (DENIED outcomes) in time window.
        
        Operational use: escalation logic checks recent violation count.
        
        Args:
            window_seconds: how far back to look
            outcome_filter: which outcome to count (default: DENIED)
        
        Returns:
            Number of matching entries in window
        """
        with self._lock:
            if not self.entries:
                return 0

            from datetime import timedelta

            now = datetime.utcnow()
            cutoff = now - timedelta(seconds=window_seconds)

            count = 0
            for entry in reversed(self.entries):
                entry_time = datetime.fromisoformat(entry.timestamp)
                if entry_time < cutoff:
                    break
                if entry.policy_outcome == outcome_filter.value:
                    count += 1

            return count

    def last_n_entries(self, n: int) -> List[LedgerEntry]:
        """Get last N entries from ledger."""
        with self._lock:
            return list(self.entries[-n:])

    def to_json(self) -> str:
        """Export entire ledger as JSON."""
        with self._lock:
            entries_dicts = [asdict(e) for e in self.entries]
            return json.dumps(
                {
                    "version": "1.0",
                    "run_counter": self.run_counter,
                    "total_entries": len(self.entries),
                    "entries": entries_dicts,
                },
                indent=2,
            )

    def from_json(self, data: str) -> None:
        """Restore ledger from JSON (for persistence/recovery)."""
        with self._lock:
            loaded = json.loads(data)
            self.run_counter = loaded["run_counter"]
            self.entries = [
                LedgerEntry(**entry_dict) for entry_dict in loaded["entries"]
            ]
            logger.info(
                f"Ledger restored from JSON: {len(self.entries)} entries, "
                f"run_counter={self.run_counter}"
            )
