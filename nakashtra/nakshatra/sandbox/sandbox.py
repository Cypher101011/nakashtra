"""
Sandbox Runtime
===============

Provides isolated execution environment for testing candidate changes safely.
All sandbox runs are read-only and cannot affect production state.
"""

import threading
import logging
import copy
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime, timezone
import uuid

logger = logging.getLogger(__name__)


@dataclass
class SandboxMetrics:
    """Metrics collected during sandbox run."""
    execution_time_ms: float
    memory_used_mb: float
    operations_count: int
    success: bool
    error: Optional[str] = None
    custom_metrics: Dict[str, float] = field(default_factory=dict)


@dataclass
class SandboxResult:
    """Result of a sandbox execution."""
    sandbox_id: str
    snapshot_id: str
    candidate_spec: Dict[str, Any]
    metrics: SandboxMetrics
    traces: List[str]
    pass_fail_flags: Dict[str, bool]
    artifact_refs: List[str]
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    
    def is_successful(self) -> bool:
        """Check if sandbox run was successful."""
        return self.metrics.success and all(self.pass_fail_flags.values())


@dataclass
class Snapshot:
    """
    Immutable snapshot of system state.
    
    Captures:
    - Memory state
    - Cognitive index state  
    - Ledger cursor
    """
    snapshot_id: str
    run_id: str
    staged_memory_snapshot_hash: str
    index_pointer: Dict[str, Any]  # Serialized cognitive index state
    ledger_cursor: int  # Last ledger sequence number
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)


class SnapshotManager:
    """
    Manages system snapshots for sandbox replay.
    """
    
    def __init__(self, ledger: Optional['TemporalLedger'] = None):
        self.ledger = ledger
        self.snapshots: Dict[str, Snapshot] = {}
        self._lock = threading.Lock()
        
        logger.info("SnapshotManager initialized")
    
    def create_snapshot(
        self,
        run_id: str,
        memory_context: 'StagedMemoryContext',
        cognitive_index: 'IntentIndexedMemory',
    ) -> str:
        """
        Create immutable snapshot of current state.
        
        Args:
            run_id: Current execution run ID
            memory_context: Staged memory context
            cognitive_index: Cognitive index
            
        Returns:
            snapshot_id
        """
        with self._lock:
            snapshot_id = str(uuid.uuid4())
            
            # Capture memory snapshot
            memory_snapshot = memory_context.snapshot()
            
            # Capture cognitive index state (deep copy for isolation)
            index_state = {
                "intents": {
                    iid: {
                        "intent_type": intent.intent_type.value,
                        "semantic_hash": intent.semantic_hash,
                        "created_at": intent.created_at,
                        "relevance_score": intent.relevance_score,
                    }
                    for iid, intent in cognitive_index.intents.items()
                },
                "semantic_tags": list(cognitive_index.semantic_index.keys()),
            }
            
            # Get ledger cursor
            ledger_cursor = len(self.ledger.entries) if self.ledger else 0
            
            snapshot = Snapshot(
                snapshot_id=snapshot_id,
                run_id=run_id,
                staged_memory_snapshot_hash=memory_snapshot.snapshot_hash or "",
                index_pointer=index_state,
                ledger_cursor=ledger_cursor,
            )
            
            self.snapshots[snapshot_id] = snapshot
            
            # Record to ledger
            if self.ledger:
                from nakshatra.temporal.ledger import CognitiveEventType
                self.ledger.record_cognitive_event(
                    event_type=CognitiveEventType.SNAPSHOT_CREATED,
                    actor="sandbox",
                    run_id=run_id,
                    entry_id=snapshot_id,
                    metadata={
                        "ledger_cursor": ledger_cursor,
                        "intents_count": len(index_state["intents"]),
                    }
                )
            
            logger.info(f"Created snapshot {snapshot_id} for run {run_id}")
            return snapshot_id
    
    def load_snapshot(self, snapshot_id: str) -> Optional[Snapshot]:
        """Load snapshot by ID."""
        with self._lock:
            return self.snapshots.get(snapshot_id)


class Sandbox:
    """
    Isolated execution environment for testing candidate changes.
    
    Features:
    - Read-only mode (no writes to production)
    - Snapshot-based state initialization
    - Metric collection
    - Trace recording
    """
    
    def __init__(
        self,
        ledger: Optional['TemporalLedger'] = None,
        snapshot_manager: Optional[SnapshotManager] = None,
    ):
        self.ledger = ledger
        self.snapshot_manager = snapshot_manager or SnapshotManager(ledger)
        self._lock = threading.Lock()
        
        logger.info("Sandbox initialized")
    
    def run(
        self,
        snapshot_id: str,
        candidate_spec: Dict[str, Any],
        test_scenarios: Optional[List[Dict[str, Any]]] = None,
    ) -> SandboxResult:
        """
        Execute candidate in isolated sandbox.
        
        Args:
            snapshot_id: Snapshot to replay from
            candidate_spec: Candidate change to test
            test_scenarios: List of test scenarios to run
            
        Returns:
            SandboxResult with metrics and traces
        """
        with self._lock:
            sandbox_id = str(uuid.uuid4())
            
            # Load snapshot
            snapshot = self.snapshot_manager.load_snapshot(snapshot_id)
            if not snapshot:
                return self._error_result(
                    sandbox_id, snapshot_id, candidate_spec,
                    "Snapshot not found"
                )
            
            traces = [f"Loaded snapshot {snapshot_id}"]
            start_time = datetime.now()
            
            try:
                # Simulate execution with candidate applied
                # In real implementation, this would:
                # 1. Clone memory/index from snapshot
                # 2. Apply candidate spec (parameter change, rule mod, etc.)
                # 3. Run test scenarios
                # 4. Collect metrics
                
                traces.append(f"Applied candidate: {candidate_spec.get('type', 'unknown')}")
                
                # Run test scenarios
                test_results = {}
                if test_scenarios:
                    for i, scenario in enumerate(test_scenarios):
                        traces.append(f"Running scenario {i+1}")
                        # Execute scenario (simplified)
                        test_results[f"scenario_{i}"] = True
                else:
                    test_results["default"] = True
                
                # Calculate metrics
                end_time = datetime.now()
                execution_time_ms = (end_time - start_time).total_seconds() * 1000
                
                metrics = SandboxMetrics(
                    execution_time_ms=execution_time_ms,
                    memory_used_mb=10.0,  # Placeholder
                    operations_count=len(traces),
                    success=True,
                )
                
                result = SandboxResult(
                    sandbox_id=sandbox_id,
                    snapshot_id=snapshot_id,
                    candidate_spec=candidate_spec,
                    metrics=metrics,
                    traces=traces,
                    pass_fail_flags=test_results,
                    artifact_refs=[],
                )
                
                # Record to ledger
                if self.ledger:
                    from nakshatra.temporal.ledger import CognitiveEventType
                    self.ledger.record_cognitive_event(
                        event_type=CognitiveEventType.SANDBOX_RUN,
                        actor="sandbox",
                        run_id=snapshot.run_id,
                        entry_id=sandbox_id,
                        metadata={
                            "snapshot_id": snapshot_id,
                            "candidate_type": candidate_spec.get("type"),
                            "success": result.is_successful(),
                            "execution_time_ms": execution_time_ms,
                        }
                    )
                
                logger.info(
                    f"Sandbox {sandbox_id} completed: "
                    f"success={result.is_successful()}, "
                    f"time={execution_time_ms:.1f}ms"
                )
                
                return result
                
            except Exception as e:
                logger.exception(f"Sandbox {sandbox_id} failed")
                return self._error_result(
                    sandbox_id, snapshot_id, candidate_spec, str(e)
                )
    
    def _error_result(
        self,
        sandbox_id: str,
        snapshot_id: str,
        candidate_spec: Dict[str, Any],
        error: str,
    ) -> SandboxResult:
        """Create error result."""
        return SandboxResult(
            sandbox_id=sandbox_id,
            snapshot_id=snapshot_id,
            candidate_spec=candidate_spec,
            metrics=SandboxMetrics(
                execution_time_ms=0,
                memory_used_mb=0,
                operations_count=0,
                success=False,
                error=error,
            ),
            traces=[f"ERROR: {error}"],
            pass_fail_flags={"error": False},
            artifact_refs=[],
        )
