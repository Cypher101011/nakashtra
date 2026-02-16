"""
Evolution Pipeline
==================

Mutation generation and fitness evaluation for safe evolution.
"""

import logging
import uuid
import threading
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

logger = logging.getLogger(__name__)


class MutationType(Enum):
    """Types of mutations that can be proposed."""
    PARAMETER = "parameter"  # Numeric parameter change
    RULE_WEIGHT = "rule_weight"  # Rule confidence/cost adjustment
    RULE_ADD = "rule_add"  # Add new rule
    RULE_REMOVE = "rule_remove"  # Remove rule


@dataclass
class Mutation:
    """A proposed mutation with provenance."""
    mutation_id: str
    mutation_type: MutationType
    origin_snapshot: str
    mutation_spec: Dict[str, Any]
    proposer_id: str
    proposed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    rationale: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FitnessReport:
    """Fitness evaluation results."""
    report_id: str
    mutation_id: str
    fitness_score: float  # [0,1]
    metrics: Dict[str, float]
    failure_modes: List[str]
    scenarios_tested: int
    passed_scenarios: int
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    def is_acceptable(self, threshold: float = 0.7) -> bool:
        """Check if fitness meets threshold."""
        return (
            self.fitness_score >= threshold and
            len(self.failure_modes) == 0 and
            self.passed_scenarios == self.scenarios_tested
        )


class MutationEngine:
    """Generates and manages candidate mutations."""
    
    def __init__(self, ledger: Optional['TemporalLedger'] = None):
        self.ledger = ledger
        self.mutations: Dict[str, Mutation] = {}
        self._lock = threading.Lock()
        logger.info("MutationEngine initialized")
    
    def propose_mutation(
        self,
        candidate_spec: Dict[str, Any],
        snapshot_id: str,
        proposer: str = "system",
    ) -> str:
        """Propose a new mutation."""
        with self._lock:
            mutation_id = str(uuid.uuid4())
            
            mutation = Mutation(
                mutation_id=mutation_id,
                mutation_type=MutationType(candidate_spec.get("type", "parameter")),
                origin_snapshot=snapshot_id,
                mutation_spec=candidate_spec,
                proposer_id=proposer,
                rationale=candidate_spec.get("rationale", ""),
            )
            
            self.mutations[mutation_id] = mutation
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.MUTATION_PROPOSAL,
                    actor=proposer,
                    entry_id=mutation_id,
                    metadata={
                        "mutation_type": mutation.mutation_type.value,
                        "snapshot_id": snapshot_id,
                    }
                )
            
            logger.info(f"Proposed mutation {mutation_id}")
            return mutation_id


class FitnessEvaluator:
    """Evaluates fitness of mutations using sandbox results."""
    
    def __init__(
        self,
        ledger: Optional['TemporalLedger'] = None,
        weights: Optional[Dict[str, float]] = None,
    ):
        self.ledger = ledger
        # Default metric weights
        self.weights = weights or {
            "correctness": 0.4,
            "performance": 0.2,
            "safety": 0.3,
            "robustness": 0.1,
        }
        logger.info("FitnessEvaluator initialized")
    
    def evaluate_mutation(
        self,
        mutation_id: str,
        sandbox_results: List['SandboxResult'],
        scenarios: List[Dict[str, Any]],
    ) -> FitnessReport:
        """
        Evaluate mutation fitness from sandbox results.
        
        Args:
            mutation_id: Mutation to evaluate
            sandbox_results: Results from sandbox runs
            scenarios: Test scenarios used
            
        Returns:
            FitnessReport with aggregated metrics
        """
        report_id = str(uuid.uuid4())
        
        # Aggregate metrics
        metrics = {}
        failure_modes = []
        passed = sum(1 for r in sandbox_results if r.is_successful())
        
        # Calculate fitness score
        if not sandbox_results:
            fitness_score = 0.0
            failure_modes.append("No sandbox results")
        else:
            # Correctness: pass rate
            correctness = passed / len(sandbox_results)
            
            # Performance: average execution time (lower is better, normalize)
            avg_time = sum(r.metrics.execution_time_ms for r in sandbox_results) / len(sandbox_results)
            performance = max(0, 1.0 - (avg_time / 1000.0))  # Assume 1s baseline
            
            # Safety: no errors
            safety = 1.0 if all(not r.metrics.error for r in sandbox_results) else 0.0
            
            # Robustness: variance in performance
            robustness = 1.0  # Simplified
            
            metrics = {
                "correctness": correctness,
                "performance": performance,
                "safety": safety,
                "robustness": robustness,
            }
            
            # Weighted sum
            fitness_score = sum(
                metrics[k] * self.weights[k]
                for k in self.weights
            )
            
            # Collect failure modes
            for result in sandbox_results:
                if result.metrics.error:
                    failure_modes.append(result.metrics.error)
        
        report = FitnessReport(
            report_id=report_id,
            mutation_id=mutation_id,
            fitness_score=fitness_score,
            metrics=metrics,
            failure_modes=failure_modes,
            scenarios_tested=len(scenarios),
            passed_scenarios=passed,
        )
        
        # Record to ledger
        if self.ledger:
            from nakshatra.temporal.ledger import CognitiveEventType
            self.ledger.record_cognitive_event(
                event_type=CognitiveEventType.FITNESS_REPORT,
                actor="fitness_evaluator",
                entry_id=report_id,
                metadata={
                    "mutation_id": mutation_id,
                    "fitness_score": fitness_score,
                    "passed_scenarios": passed,
                    "total_scenarios": len(scenarios),
                    "is_acceptable": report.is_acceptable(),
                }
            )
        
        logger.info(
            f"Fitness report {report_id}: "
            f"score={fitness_score:.3f}, passed={passed}/{len(scenarios)}"
        )
        
        return report
