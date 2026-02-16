"""
Promotion Pipeline
==================

Governance-gated promotion of mutations into law with full audit trail.
"""

import logging
import uuid
import threading
from typing import Dict, Any, List, Optional, Set
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

logger = logging.getLogger(__name__)


class PromotionStatus(Enum):
    """Status of a promotion proposal."""
    PROPOSED = "proposed"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMMITTED = "committed"
    ROLLED_BACK = "rolled_back"


@dataclass
class PromotionProposal:
    """A proposal to promote a mutation to law."""
    proposal_id: str
    mutation_id: str
    fitness_report_id: str
    status: PromotionStatus
    proposed_at: str
    proposed_by: str
    approvals: List[Dict[str, str]] = field(default_factory=list)  # [{approver, timestamp}]
    rejections: List[Dict[str, str]] = field(default_factory=list)
    required_approvals: int = 2
    commit_hash: Optional[str] = None  # Set when committed
    rollback_reason: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def has_quorum(self) -> bool:
        """Check if proposal has enough approvals."""
        return len(self.approvals) >= self.required_approvals
    
    def can_commit(self) -> bool:
        """Check if proposal can be committed."""
        return (
            self.status == PromotionStatus.APPROVED and
            self.has_quorum() and
            len(self.rejections) == 0
        )


class PromotionPipeline:
    """
    Manages promotion lifecycle with governance.
    
    Workflow:
    1. Proposal created with fitness report
    2. Governance review and approvals
    3. Quorum check
    4. Commit to staged memory → law
    5. Monitor and rollback if needed
    """
    
    def __init__(
        self,
        ledger: Optional['TemporalLedger'] = None,
        memory_context: Optional['StagedMemoryContext'] = None,
        required_approvals: int = 2,
    ):
        self.ledger = ledger
        self.memory_context = memory_context
        self.required_approvals = required_approvals
        
        self.proposals: Dict[str, PromotionProposal] = {}
        self._lock = threading.Lock()
        
        logger.info(
            f"PromotionPipeline initialized: "
            f"required_approvals={required_approvals}"
        )
    
    def propose_promotion(
        self,
        mutation_id: str,
        fitness_report_id: str,
        proposer: str = "system",
    ) -> str:
        """
        Create promotion proposal.
        
        Args:
            mutation_id: Mutation to promote
            fitness_report_id: Associated fitness report
            proposer: Who is proposing
            
        Returns:
            proposal_id
        """
        with self._lock:
            proposal_id = str(uuid.uuid4())
            
            proposal = PromotionProposal(
                proposal_id=proposal_id,
                mutation_id=mutation_id,
                fitness_report_id=fitness_report_id,
                status=PromotionStatus.PROPOSED,
                proposed_at=datetime.now(timezone.utc).isoformat(),
                proposed_by=proposer,
                required_approvals=self.required_approvals,
            )
            
            self.proposals[proposal_id] = proposal
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.PROMOTION_PROPOSAL,
                    actor=proposer,
                    entry_id=proposal_id,
                    metadata={
                        "mutation_id": mutation_id,
                        "fitness_report_id": fitness_report_id,
                        "required_approvals": self.required_approvals,
                    }
                )
            
            logger.info(f"Created promotion proposal {proposal_id}")
            return proposal_id
    
    def approve_promotion(
        self,
        proposal_id: str,
        approver_id: str,
    ) -> bool:
        """
        Approve a promotion proposal.
        
        Args:
            proposal_id: Proposal to approve
            approver_id: Who is approving
            
        Returns:
            True if approved, False if not found or already decided
        """
        with self._lock:
            if proposal_id not in self.proposals:
                return False
            
            proposal = self.proposals[proposal_id]
            
            if proposal.status not in (PromotionStatus.PROPOSED, PromotionStatus.UNDER_REVIEW):
                logger.warning(
                    f"Cannot approve proposal {proposal_id}: "
                    f"status={proposal.status.value}"
                )
                return False
            
            # Add approval
            approval = {
                "approver": approver_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            proposal.approvals.append(approval)
            
            # Update status
            proposal.status = PromotionStatus.UNDER_REVIEW
            if proposal.has_quorum():
                proposal.status = PromotionStatus.APPROVED
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.PROMOTION_APPROVED,
                    actor=approver_id,
                    entry_id=proposal_id,
                    metadata={
                        "approvals_count": len(proposal.approvals),
                        "has_quorum": proposal.has_quorum(),
                    }
                )
            
            logger.info(
                f"Proposal {proposal_id} approved by {approver_id}: "
                f"{len(proposal.approvals)}/{proposal.required_approvals}"
            )
            
            return True
    
    def execute_promotion(
        self,
        proposal_id: str,
        commit_params: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """
        Execute promotion: commit mutation to law.
        
        Args:
            proposal_id: Proposal to execute
            commit_params: Optional commit parameters
            
        Returns:
            commit_hash if successful, None otherwise
        """
        with self._lock:
            if proposal_id not in self.proposals:
                return None
            
            proposal = self.proposals[proposal_id]
            
            if not proposal.can_commit():
                logger.warning(
                    f"Cannot commit proposal {proposal_id}: "
                    f"status={proposal.status.value}, "
                    f"quorum={proposal.has_quorum()}"
                )
                return None
            
            # Commit to memory (simplified - actual implementation would
            # apply the mutation to the system configuration/rules)
            if self.memory_context:
                commit_hash, _ = self.memory_context.commit(
                    policy_verdict="PROMOTION_APPROVED"
                )
            else:
                commit_hash = f"commit_{uuid.uuid4().hex[:8]}"
            
            # Update proposal
            proposal.status = PromotionStatus.COMMITTED
            proposal.commit_hash = commit_hash
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.PROMOTION_COMMIT,
                    actor="promotion_pipeline",
                    entry_id=proposal_id,
                    commit_hash=commit_hash,
                    metadata={
                        "mutation_id": proposal.mutation_id,
                        "approvals_count": len(proposal.approvals),
                    }
                )
            
            logger.info(
                f"Promoted mutation {proposal.mutation_id}: "
                f"proposal={proposal_id}, commit={commit_hash}"
            )
            
            return commit_hash
    
    def rollback_promotion(
        self,
        proposal_id: str,
        reason: str,
    ) -> bool:
        """
        Rollback a committed promotion.
        
        Args:
            proposal_id: Proposal to rollback
            reason: Reason for rollback
            
        Returns:
            True if rolled back, False otherwise
        """
        with self._lock:
            if proposal_id not in self.proposals:
                return False
            
            proposal = self.proposals[proposal_id]
            
            if proposal.status != PromotionStatus.COMMITTED:
                logger.warning(
                    f"Cannot rollback proposal {proposal_id}: "
                    f"status={proposal.status.value}"
                )
                return False
            
            # Perform rollback (simplified - actual implementation would
            # revert system state to pre-promotion)
            proposal.status = PromotionStatus.ROLLED_BACK
            proposal.rollback_reason = reason
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.PROMOTION_ROLLBACK,
                    actor="promotion_pipeline",
                    entry_id=proposal_id,
                    metadata={
                        "mutation_id": proposal.mutation_id,
                        "commit_hash": proposal.commit_hash,
                        "reason": reason,
                    }
                )
            
            logger.info(
                f"Rolled back promotion {proposal_id}: {reason}"
            )
            
            return True
    
    def get_pending_proposals(self) -> List[PromotionProposal]:
        """Get proposals awaiting review."""
        with self._lock:
            return [
                p for p in self.proposals.values()
                if p.status in (PromotionStatus.PROPOSED, PromotionStatus.UNDER_REVIEW)
            ]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get promotion statistics."""
        with self._lock:
            stats = {
                "total_proposals": len(self.proposals),
            }
            for status in PromotionStatus:
                count = sum(
                    1 for p in self.proposals.values()
                    if p.status == status
                )
                stats[f"status_{status.value}"] = count
            return stats
