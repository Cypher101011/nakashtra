"""
Symbolic Reasoning Engine
==========================

Provides deterministic, explainable reasoning with forward and backward chaining.
All reasoning steps are traceable and auditable.
"""

import threading
import logging
from typing import List, Dict, Any, Optional, Set, Tuple
from datetime import datetime, timezone
import uuid
import hashlib
import json

from nakshatra.cognitive.interfaces import (
    IReasonerAPI, Rule, RuleType, Concept, ExecutionContext,
    CandidateAction, Explanation, ReasoningStep
)

logger = logging.getLogger(__name__)


class SymbolicReasoner(IReasonerAPI):
    """
    Symbolic reasoning engine with forward/backward chaining.
    
    Features:
    - Deterministic logical inference
    - Multi-step causal chaining with depth limits
    - Explainable reasoning traces
    - Rule confidence propagation
    """
    
    def __init__(
        self,
        ledger: Optional['TemporalLedger'] = None,
        max_chain_depth: int = 10,
        min_confidence: float = 0.3,
    ):
        self.ledger = ledger
        self.max_chain_depth = max_chain_depth
        self.min_confidence = min_confidence
        
        self.rules: Dict[str, Rule] = {}
        self.concepts: Dict[str, Concept] = {}
        self._lock = threading.Lock()
        
        # Caches for performance
        self._premise_index: Dict[str, List[str]] = {}  # premise → rule_ids
        self._conclusion_index: Dict[str, List[str]] = {}  # conclusion → rule_ids
        
        logger.info(
            f"SymbolicReasoner initialized: "
            f"max_depth={max_chain_depth}, min_confidence={min_confidence}"
        )
    
    def propose_actions(
        self,
        context: ExecutionContext,
        k: int = 5
    ) -> List[CandidateAction]:
        """
        Propose candidate actions using forward chaining from current state.
        """
        with self._lock:
            # Extract current facts from context
            current_facts = self._extract_facts(context)
            
            # Forward chain to find reachable conclusions
            candidates = []
            visited = set()
            
            for fact in current_facts:
                chains = self._forward_chain(
                    start_facts=[fact],
                    max_depth=self.max_chain_depth,
                    visited=visited
                )
                
                for chain in chains:
                    # Convert chain to candidate action
                    candidate = self._chain_to_candidate(chain, context)
                    if candidate and candidate.confidence >= self.min_confidence:
                        candidates.append(candidate)
            
            # Sort by score and return top-k
            candidates.sort(key=lambda c: c.score, reverse=True)
            top_candidates = candidates[:k]
            
            # Record reasoning proposal to ledger
            if self.ledger and top_candidates:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.REASONING_PROPOSAL,
                    actor="reasoner",
                    run_id=context.run_id,
                    metadata={
                        "context_id": context.context_id,
                        "candidates_count": len(top_candidates),
                        "top_scores": [c.score for c in top_candidates[:3]],
                    }
                )
            
            return top_candidates
    
    def explain(self, candidate_id: str) -> Explanation:
        """Generate explanation for a candidate action."""
        # In a real impl, we'd store candidates and retrieve them
        # For now, return a basic explanation structure
        return Explanation(
            target_id=candidate_id,
            summary=f"Explanation for candidate {candidate_id}",
            reasoning_steps=[],
            alternative_paths=[],
            confidence=0.8,
        )
    
    def add_rule(self, rule: Rule) -> str:
        """Add a reasoning rule with indexing."""
        with self._lock:
            self.rules[rule.rule_id] = rule
            
            # Update premise index
            for premise in rule.premises:
                if premise not in self._premise_index:
                    self._premise_index[premise] = []
                self._premise_index[premise].append(rule.rule_id)
            
            # Update conclusion index
            for conclusion in rule.conclusions:
                if conclusion not in self._conclusion_index:
                    self._conclusion_index[conclusion] = []
                self._conclusion_index[conclusion].append(rule.rule_id)
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.RULE_ADDED,
                    actor="reasoner",
                    entry_id=rule.rule_id,
                    metadata={
                        "rule_type": rule.rule_type.value,
                        "premises_count": len(rule.premises),
                        "conclusions_count": len(rule.conclusions),
                        "confidence": rule.confidence,
                    }
                )
            
            logger.info(f"Added rule: {rule.rule_id}")
            return rule.rule_id
    
    def remove_rule(self, rule_id: str) -> bool:
        """Remove a rule and update indexes."""
        with self._lock:
            if rule_id not in self.rules:
                return False
            
            rule = self.rules[rule_id]
            
            # Remove from premise index
            for premise in rule.premises:
                if premise in self._premise_index:
                    self._premise_index[premise].remove(rule_id)
            
            # Remove from conclusion index
            for conclusion in rule.conclusions:
                if conclusion in self._conclusion_index:
                    self._conclusion_index[conclusion].remove(rule_id)
            
            # Remove rule
            del self.rules[rule_id]
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.RULE_REMOVED,
                    actor="reasoner",
                    entry_id=rule_id,
                    metadata={"reason": "explicit_removal"}
                )
            
            logger.info(f"Removed rule: {rule_id}")
            return True
    
    def summarize_concepts(
        self,
        context: ExecutionContext
    ) -> List[Concept]:
        """Extract concepts from patterns in context."""
        with self._lock:
            # Simple pattern extraction
            concepts = []
            
            # Look for repeated patterns in state
            state_keys = list(context.current_state.keys())
            if len(state_keys) > 1:
                concept = Concept(
                    concept_id=str(uuid.uuid4()),
                    name=f"state_pattern_{len(state_keys)}",
                    description=f"State with {len(state_keys)} attributes",
                    pattern_refs=state_keys,
                    confidence=0.7,
                    tags=["state", "pattern"],
                )
                concepts.append(concept)
                self.concepts[concept.concept_id] = concept
            
            return concepts
    
    def evaluate_chain(
        self,
        start_premises: List[str],
        goal: str,
        max_depth: int = 10
    ) -> Optional[List[ReasoningStep]]:
        """
        Find reasoning chain using backward chaining from goal.
        """
        with self._lock:
            return self._backward_chain(goal, start_premises, max_depth)
    
    def _extract_facts(self, context: ExecutionContext) -> Set[str]:
        """Extract logical facts from execution context."""
        facts = set()
        
        # Convert state to facts
        for key, value in context.current_state.items():
            facts.add(f"{key}={value}")
        
        # Add goals as potential facts
        facts.update(context.goals)
        
        # Add constraints
        facts.update(context.constraints)
        
        return facts
    
    def _forward_chain(
        self,
        start_facts: List[str],
        max_depth: int,
        visited: Optional[Set[str]] = None
    ) -> List[List[ReasoningStep]]:
        """
        Forward chaining: derive conclusions from facts.
        Returns all possible reasoning chains.
        """
        if visited is None:
            visited = set()
        
        chains = []
        current_facts = set(start_facts)
        
        for depth in range(max_depth):
            new_conclusions = set()
            
            for fact in current_facts:
                if fact in visited:
                    continue
                visited.add(fact)
                
                # Find rules that match this premise
                matching_rules = self._premise_index.get(fact, [])
                
                for rule_id in matching_rules:
                    rule = self.rules[rule_id]
                    
                    # Check if all premises are satisfied
                    if all(p in current_facts for p in rule.premises):
                        # Apply rule
                        step = ReasoningStep(
                            step_id=str(uuid.uuid4()),
                            rule_applied=rule_id,
                            premises_matched=rule.premises,
                            conclusions_derived=rule.conclusions,
                            confidence=rule.confidence,
                        )
                        
                        # Add conclusions to facts
                        for conclusion in rule.conclusions:
                            new_conclusions.add(conclusion)
                        
                        chains.append([step])
            
            if not new_conclusions:
                break
            
            current_facts.update(new_conclusions)
        
        return chains
    
    def _backward_chain(
        self,
        goal: str,
        known_facts: List[str],
        max_depth: int,
        depth: int = 0
    ) -> Optional[List[ReasoningStep]]:
        """
        Backward chaining: find path from goal to known facts.
        """
        if depth >= max_depth:
            return None
        
        # Check if goal is already a known fact
        if goal in known_facts:
            return []
        
        # Find rules that conclude the goal
        matching_rules = self._conclusion_index.get(goal, [])
        
        for rule_id in matching_rules:
            rule = self.rules[rule_id]
            
            # Try to prove all premises
            premise_chains = []
            all_provable = True
            
            for premise in rule.premises:
                chain = self._backward_chain(
                    premise, known_facts, max_depth, depth + 1
                )
                if chain is None:
                    all_provable = False
                    break
                premise_chains.extend(chain)
            
            if all_provable:
                # Construct the full chain
                step = ReasoningStep(
                    step_id=str(uuid.uuid4()),
                    rule_applied=rule_id,
                    premises_matched=rule.premises,
                    conclusions_derived=[goal],
                    confidence=rule.confidence,
                )
                return premise_chains + [step]
        
        return None
    
    def _chain_to_candidate(
        self,
        chain: List[ReasoningStep],
        context: ExecutionContext
    ) -> Optional[CandidateAction]:
        """Convert reasoning chain to candidate action."""
        if not chain:
            return None
        
        # Calculate aggregate confidence
        confidence = 1.0
        for step in chain:
            confidence *= step.confidence
        
        # Extract final conclusions as action spec
        final_conclusions = chain[-1].conclusions_derived
        
        # Create candidate
        return CandidateAction(
            action_id=str(uuid.uuid4()),
            action_spec={
                "type": "reasoned_action",
                "conclusions": final_conclusions,
                "chain_length": len(chain),
            },
            score=confidence,
            provenance_refs=[step.rule_applied for step in chain],
            reasoning_trace=chain,
            estimated_cost=sum(
                self.rules[step.rule_applied].cost
                for step in chain
            ),
            estimated_benefit=confidence,
            confidence=confidence,
        )
    
    def get_stats(self) -> Dict[str, Any]:
        """Get reasoner statistics."""
        with self._lock:
            return {
                "total_rules": len(self.rules),
                "total_concepts": len(self.concepts),
                "indexed_premises": len(self._premise_index),
                "indexed_conclusions": len(self._conclusion_index),
            }
