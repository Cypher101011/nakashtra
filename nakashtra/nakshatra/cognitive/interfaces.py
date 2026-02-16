"""
Reasoning Layer Interfaces
===========================

Formal API specifications for reasoning primitives.
Provides symbolic and neuro-symbolic reasoning capabilities with full explainability.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Set
from enum import Enum
from datetime import datetime, timezone
import uuid


class RuleType(Enum):
    """Types of reasoning rules."""
    FORWARD_CHAIN = "forward_chain"  # If premises → then conclusions
    BACKWARD_CHAIN = "backward_chain"  # Goal-seeking
    CONSTRAINT = "constraint"  # Must satisfy
    HEURISTIC = "heuristic"  # Preference/scoring


@dataclass
class Rule:
    """
    A reasoning rule with provenance and confidence.
    
    Immutable once created to ensure audit trail.
    """
    rule_id: str
    rule_type: RuleType
    premises: List[str]  # Logical conditions
    conclusions: List[str]  # Logical outcomes
    confidence: float  # [0,1] confidence in rule
    cost: float  # Computational/resource cost
    domain_tags: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    created_by: str = "system"
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if not 0 <= self.confidence <= 1:
            raise ValueError(f"Confidence must be in [0,1], got {self.confidence}")
        if self.cost < 0:
            raise ValueError(f"Cost must be non-negative, got {self.cost}")


@dataclass
class Concept:
    """
    An extracted concept/abstraction from patterns.
    """
    concept_id: str
    name: str
    description: str
    pattern_refs: List[str]  # References to underlying patterns
    confidence: float
    usage_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    tags: List[str] = field(default_factory=list)


@dataclass
class ExecutionContext:
    """
    Context for reasoning operations.
    Captures current state, goals, and constraints.
    """
    context_id: str
    run_id: Optional[str]
    current_state: Dict[str, Any]
    goals: List[str]
    constraints: List[str]
    available_actions: List[str]
    history_summary: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ReasoningStep:
    """
    A single step in a reasoning trace.
    """
    step_id: str
    rule_applied: str  # rule_id
    premises_matched: List[str]
    conclusions_derived: List[str]
    confidence: float
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class CandidateAction:
    """
    A proposed action with explainable reasoning provenance.
    """
    action_id: str
    action_spec: Dict[str, Any]  # The actual action to execute
    score: float  # Overall score [0,1]
    provenance_refs: List[str]  # rule_ids that led to this
    reasoning_trace: List[ReasoningStep]  # Full reasoning chain
    estimated_cost: float
    estimated_benefit: float
    confidence: float
    proposed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def get_explanation(self) -> str:
        """Generate human-readable explanation."""
        explanation = [
            f"Action: {self.action_spec.get('type', 'unknown')}",
            f"Score: {self.score:.3f} (confidence: {self.confidence:.3f})",
            f"Reasoning chain ({len(self.reasoning_trace)} steps):"
        ]
        
        for i, step in enumerate(self.reasoning_trace, 1):
            explanation.append(
                f"  {i}. Applied rule {step.rule_applied}: "
                f"{' + '.join(step.premises_matched)} → "
                f"{' + '.join(step.conclusions_derived)}"
            )
        
        return "\n".join(explanation)


@dataclass
class Explanation:
    """
    Detailed explanation for a reasoning outcome.
    """
    target_id: str  # What we're explaining
    summary: str
    reasoning_steps: List[ReasoningStep]
    alternative_paths: List[List[ReasoningStep]]  # Other paths considered
    confidence: float
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class IReasonerAPI:
    """
    Interface for reasoning engine.
    All implementations must provide these methods.
    """
    
    def propose_actions(
        self,
        context: ExecutionContext,
        k: int = 5
    ) -> List[CandidateAction]:
        """
        Propose top-k candidate actions for given context.
        
        Args:
            context: Current execution context
            k: Number of candidates to return
            
        Returns:
            List of CandidateAction sorted by score (descending)
        """
        raise NotImplementedError
    
    def explain(self, candidate_id: str) -> Explanation:
        """
        Generate detailed explanation for a candidate.
        
        Args:
            candidate_id: ID of candidate to explain
            
        Returns:
            Explanation object with reasoning trace
        """
        raise NotImplementedError
    
    def add_rule(self, rule: Rule) -> str:
        """
        Add a reasoning rule to the rule base.
        
        Args:
            rule: Rule to add
            
        Returns:
            rule_id of added rule
        """
        raise NotImplementedError
    
    def remove_rule(self, rule_id: str) -> bool:
        """
        Remove a rule from the rule base.
        
        Args:
            rule_id: ID of rule to remove
            
        Returns:
            True if removed, False if not found
        """
        raise NotImplementedError
    
    def summarize_concepts(
        self,
        context: ExecutionContext
    ) -> List[Concept]:
        """
        Extract high-level concepts from context.
        
        Args:
            context: Current execution context
            
        Returns:
            List of extracted concepts
        """
        raise NotImplementedError
    
    def evaluate_chain(
        self,
        start_premises: List[str],
        goal: str,
        max_depth: int = 10
    ) -> Optional[List[ReasoningStep]]:
        """
        Find reasoning chain from premises to goal.
        
        Args:
            start_premises: Starting conditions
            goal: Target conclusion
            max_depth: Maximum chain length
            
        Returns:
            Reasoning chain if found, None otherwise
        """
        raise NotImplementedError


def create_execution_context(
    run_id: Optional[str] = None,
    current_state: Optional[Dict[str, Any]] = None,
    goals: Optional[List[str]] = None,
) -> ExecutionContext:
    """Helper to create execution context."""
    return ExecutionContext(
        context_id=str(uuid.uuid4()),
        run_id=run_id,
        current_state=current_state or {},
        goals=goals or [],
        constraints=[],
        available_actions=[],
    )
