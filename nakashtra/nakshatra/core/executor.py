from dataclasses import dataclass
from typing import Dict, Any, Optional, Tuple
import logging
import threading
import uuid
import hashlib
import json
from datetime import datetime

from nakshatra.memory.staged_context import StagedMemoryContext, SessionContext
from nakshatra.core.policy import PolicyEngine  
from nakshatra.core.states import ExecutionState, PhaseViolationError, PolicyViolationError
from nakshatra.temporal.ledger import TemporalLedger, PolicyOutcome
from nakshatra.trace.execution_trace import ExecutionTraceStore, PolicyDecision
from nakshatra.governance.escalation import EscalationEngine, SystemMode
from nakshatra.cognitive.memory_index import IntentIndexedMemory, IntentType
from nakshatra.cognitive.learning_gates import SafeLearningGate
from nakshatra.cognitive.continuity import CognitiveMemoryBridge
from nakshatra.cognitive.adaptation import AdaptationEngine

logger = logging.getLogger(__name__)

@dataclass
class ExecutionResult:
    task_id: str
    success: bool
    output: Any = None
    error: Optional[str] = None
    failed_phase: Optional[ExecutionState] = None
    policy_denied: bool = False
    run_id: Optional[str] = None  # Level-8: execution trace identity
    memory_committed: bool = False  # Level-8: staging result
    staged_writes: int = 0  # Level-8: count of staged writes


class Executor:
    """
    Central Execution Engine (Level-8 with Staged Memory Authority).
    
    Execution flow with memory staging:
    1. PRE_CHECK: read-only policy evaluation
    2. EXECUTING: writes staged (not committed)
    3. POST_COMMIT: policy checks staged writes, then COMMIT or ROLLBACK
    """

    _LEGAL_TRANSITIONS = {
        ExecutionState.IDLE: {ExecutionState.PRE_CHECK},
        ExecutionState.PRE_CHECK: {ExecutionState.EXECUTING},
        ExecutionState.EXECUTING: {ExecutionState.POST_COMMIT},
        ExecutionState.POST_COMMIT: {ExecutionState.IDLE},
    }

    def __init__(
        self, 
        memory: Optional[StagedMemoryContext] = None, 
        policy_engine: Optional[PolicyEngine] = None,
        ledger: Optional[TemporalLedger] = None,
        trace_store: Optional[ExecutionTraceStore] = None,
        escalation_engine: Optional[EscalationEngine] = None,
    ):
        if memory is None:
            self.memory = StagedMemoryContext()
        else:
            required_methods = (
                "stage_write",
                "commit",
                "rollback",
                "freeze",
                "unfreeze",
                "is_frozen",
                "snapshot",
            )
            if not all(hasattr(memory, m) for m in required_methods):
                raise TypeError(
                    "Executor requires a StagedMemoryContext-like object for Level-8 execution. "
                    f"Got {type(memory).__name__} instead."
                )
            self.memory = memory
        
        self.policy_engine = policy_engine
        self.ledger = ledger or TemporalLedger()
        self.trace_store = trace_store or ExecutionTraceStore()
        self.escalation_engine = escalation_engine
        
        self.intent_memory = IntentIndexedMemory()
        self.learning_gate = SafeLearningGate()
        self.cognitive_bridge = CognitiveMemoryBridge()
        self.adaptation_engine = AdaptationEngine()
        
        self.state = ExecutionState.IDLE
        self._lock = threading.Lock()
        self.run_id = None
        self.trace = None

    def run(self, task_id: str, input_payload: Dict[str, Any]) -> ExecutionResult:
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("Executor is already running another task")

        failed_phase: Optional[ExecutionState] = None
        memory_committed = False
        staged_writes = 0
        pre_check_approved = False

        try:
            # Level-8: Check system mode before execution (accumulated consequence)
            if self.escalation_engine:
                can_execute, reason = self.escalation_engine.can_execute()
                if not can_execute:
                    logger.error(f"Execution prohibited: {reason}")
                    raise PolicyViolationError(f"System mode prevents execution: {reason}")
            
            # Level-7: Allocate run_id from TemporalLedger (monotonic, never reused)
            self.run_id = self.ledger.allocate_run_id()
            
            # Level-8 F1: Pass run_id to memory context (for audit consistency)
            self.memory.run_id = self.run_id
            
            input_hash = hashlib.sha256(json.dumps(input_payload).encode()).hexdigest()
            
            # Level-7.5: Create execution trace for auditability
            self.trace = self.trace_store.create_trace(self.run_id, input_hash)
            self.trace.append_entry(
                phase="INIT",
                operation=f"Starting execution for task {task_id}",
            )
            
            logger.info(f"Executor: starting task {task_id} (run_id={self.run_id})")

            # --- PHASE 1: PRE-CHECK ---
            self._transition(ExecutionState.PRE_CHECK)
            failed_phase = self.state 
            self._pre_check(task_id, input_payload)
            pre_check_approved = True

            # --- PHASE 2: EXECUTING (STAGING) ---
            self._transition(ExecutionState.EXECUTING)
            failed_phase = self.state
            self.memory.freeze()  # Open write staging area
            output = self._execute_step(input_payload)
            staged_writes = self.memory.staged_count

            # --- PHASE 3: POST-COMMIT (COMMIT/ROLLBACK) ---
            self._transition(ExecutionState.POST_COMMIT)
            self.memory.unfreeze()  # Close staging, open commit decision
            failed_phase = self.state 
            memory_committed = self._post_commit(task_id, input_payload, output, staged_writes)

            # --- RETURN TO IDLE ---
            self._transition(ExecutionState.IDLE)

            # Level-7.5: Seal execution trace
            if self.trace:
                trace_hash = self.trace.seal("APPROVED" if memory_committed else "DENIED")
            
            # Level-7: Seal execution entry to TemporalLedger
            executor_state_hash = self._hash_executor_state()
            commit_hash = self.memory.get_current_hash() if memory_committed else ""
            memory_diff_hash = self.memory.get_staged_hash() if staged_writes > 0 else ""
            
            self.ledger.seal_entry(
                run_id=self.run_id,
                executor_state_hash=executor_state_hash,
                policy_outcome=PolicyOutcome.APPROVED if memory_committed else PolicyOutcome.DENIED,
                memory_diff_hash=memory_diff_hash,
                commit_hash=commit_hash,
                input_hash=input_hash,
            )
            
            if memory_committed:
                self.cognitive_bridge.capture_state(
                    run_id=self.run_id,
                    goals=[],
                    constraints=[],
                    recent_decisions=[{
                        "task_id": task_id,
                        "outcome": "approved",
                        "timestamp": datetime.now().isoformat(),
                    }],
                )
                
                self.intent_memory.create_intent(
                    intent_type=IntentType.OUTCOME if memory_committed else IntentType.VIOLATION,
                    content={"task_id": task_id, "success": memory_committed},
                    semantic_tags=[task_id, "execution"],
                )

            return ExecutionResult(
                task_id=task_id,
                success=True,
                output=output,
                run_id=self.run_id,
                memory_committed=memory_committed,
                staged_writes=staged_writes
            )

        except PolicyViolationError as e:
            logger.warning(f"Policy denied execution in phase {self.state}: {e}")
            # Level-8: Rollback any staged writes on policy denial
            if self.state == ExecutionState.POST_COMMIT:
                self.memory.rollback(reason="Policy Denial")
            
            # Level-7.5: Seal trace with DENIED outcome
            if self.trace:
                self.trace.seal("DENIED")
            
            # Level-8: Record violation for escalation tracking
            if self.escalation_engine and self.run_id:
                self.escalation_engine.record_violation(
                    run_id=self.run_id,
                    violation_type="POLICY_DENIED",
                    severity=5,
                    description=str(e),
                )
                # Evaluate if escalation is triggered
                if self.escalation_engine.evaluate_escalation():
                    logger.critical("System escalated due to violation accumulation")
            
            # Level-7: Seal DENIED outcome to TemporalLedger
            executor_state_hash = self._hash_executor_state()
            memory_diff_hash = self.memory.get_staged_hash() if staged_writes > 0 else ""
            self.ledger.seal_entry(
                run_id=self.run_id,
                executor_state_hash=executor_state_hash,
                policy_outcome=PolicyOutcome.DENIED,
                memory_diff_hash=memory_diff_hash,
                commit_hash="",
                input_hash=input_hash,
            )
            
            self._emergency_cleanup()
            return ExecutionResult(
                task_id=task_id,
                success=False,
                error=str(e),
                failed_phase=failed_phase,
                policy_denied=True,
                run_id=self.run_id,
                memory_committed=False,
                staged_writes=staged_writes
            )

        except Exception as e:
            logger.error(f"Executor failure in phase {self.state}: {e}")
            # Level-8: Rollback on any other failure
            if self.state == ExecutionState.POST_COMMIT:
                self.memory.rollback(reason=f"Execution Error: {str(e)}")
            
            # Level-7.5: Seal trace with ERROR outcome
            if self.trace:
                self.trace.append_entry(
                    phase="ERROR",
                    operation="Execution failed",
                    exception=str(e),
                )
                self.trace.seal("ERROR")
            
            # Level-8: Record exception as violation
            if self.escalation_engine and self.run_id:
                self.escalation_engine.record_violation(
                    run_id=self.run_id,
                    violation_type="EXCEPTION",
                    severity=7,
                    description=str(e),
                )
                # Evaluate if escalation is triggered
                if self.escalation_engine.evaluate_escalation():
                    logger.critical("System escalated due to exception accumulation")
            
            # Level-7: Seal exception to TemporalLedger
            executor_state_hash = self._hash_executor_state()
            memory_diff_hash = self.memory.get_staged_hash() if staged_writes > 0 else ""
            self.ledger.seal_entry(
                run_id=self.run_id,
                executor_state_hash=executor_state_hash,
                policy_outcome=PolicyOutcome.DENIED,
                memory_diff_hash=memory_diff_hash,
                commit_hash="",
                input_hash=input_hash,
                exception=str(e),
            )
            
            self._emergency_cleanup()
            return ExecutionResult(
                task_id=task_id,
                success=False,
                error=str(e),
                failed_phase=failed_phase,
                policy_denied=False,
                run_id=self.run_id,
                memory_committed=False,
                staged_writes=staged_writes
            )

        finally:
            self._lock.release()

    def _emergency_cleanup(self):
        if self.memory.is_frozen:
            self.memory.unfreeze()
        self.state = ExecutionState.IDLE

    def _pre_check(self, task_id: str, payload: Dict[str, Any]) -> None:
        if self.memory.is_frozen:
            raise PhaseViolationError("Memory must not be frozen during PRE_CHECK")

        if self.policy_engine:
            result = self.policy_engine.evaluate(
                phase=ExecutionState.PRE_CHECK,
                task_id=task_id,
                input_payload=payload,
                output=None,
                context={}
            )
            
            # Level-7.5: Record policy decision in trace
            if self.trace:
                decision = PolicyDecision(
                    decision_type="PRE_CHECK",
                    timestamp=datetime.utcnow().isoformat(),
                    rule_id=getattr(result, 'rule_id', None),
                    verdict="DENIED" if result.denied else "APPROVED",
                    reason=getattr(result, 'reason', None),
                    context_hash=hashlib.sha256(json.dumps(payload).encode()).hexdigest(),
                )
                self.trace.append_entry(
                    phase="PRE_CHECK",
                    operation=f"Policy evaluation: {decision.verdict}",
                    policy_decision=decision,
                )
            
            if result.denied:
                raise PolicyViolationError(f"Policy denied PRE_CHECK: {result.reason} (Rule: {result.rule_id})")

    def _execute_step(self, payload: Dict[str, Any]) -> Any:
        if not self.memory.is_frozen:
            raise PhaseViolationError("Memory must be frozen during EXECUTING")
        
        # Level-7.5: Record execution phase in trace
        if self.trace:
            self.trace.append_entry(
                phase="EXECUTING",
                operation="Executing main logic",
            )
        
        return "Executed"

    def _post_commit(self, task_id: str, payload: Dict[str, Any], output: Any, staged_writes: int) -> bool:
        """
        Level-8 POST_COMMIT with staged memory authority.
        
        1. Evaluate policy on staged writes
        2. If approved: COMMIT staged writes to persistent buffer
        3. If denied: ROLLBACK (discard staged writes)
        
        Returns: True if committed, False if rolled back
        """
        if self.memory.is_frozen:
            raise PhaseViolationError("Memory must be unfrozen during POST_COMMIT")

        policy_approved = True
        result = None  # Initialize result to None
        
        if self.policy_engine:
            # Defensive: output may be None or incomplete
            staged_writes_list = getattr(self.memory, "get_staged_writes", lambda: [])()
            
            result = self.policy_engine.evaluate(
                phase=ExecutionState.POST_COMMIT,
                task_id=task_id,
                input_payload=payload,
                output=output if output is not None else {},
                context={
                    "staged_writes": staged_writes_list,
                    "staged_count": staged_writes
                }
            )
            if result.denied:
                policy_approved = False
                logger.warning(f"Policy denied POST_COMMIT: {result.reason}")
        
        if policy_approved:
            # Record approval decision in trace
            if self.trace:
                decision = PolicyDecision(
                    decision_type="POST_COMMIT",
                    timestamp=datetime.utcnow().isoformat(),
                    rule_id=getattr(result, 'rule_id', None) if result else None,
                    verdict="APPROVED",
                    reason=None,
                    context_hash="",
                )
                self.trace.append_entry(
                    phase="POST_COMMIT",
                    operation="Memory commit approved",
                    policy_decision=decision,
                )
            
            # Commit staged writes to persistent buffer
            new_hash, commit_count = self.memory.commit(policy_verdict="APPROVED")
            hash_preview = new_hash[:8] if new_hash else "None"
            logger.info(f"Memory committed: {commit_count} writes, new_hash={hash_preview}...")
            return True
        else:
            # Record denial decision in trace
            if self.trace:
                decision = PolicyDecision(
                    decision_type="POST_COMMIT",
                    timestamp=datetime.utcnow().isoformat(),
                    rule_id=getattr(result, 'rule_id', None),
                    verdict="DENIED",
                    reason=getattr(result, 'reason', None),
                    context_hash="",
                )
                self.trace.append_entry(
                    phase="POST_COMMIT",
                    operation="Memory commit denied",
                    policy_decision=decision,
                )
            
            # Rollback staged writes
            discarded = self.memory.rollback(reason="Policy Denial")
            logger.warning(f"Memory rolled back: {discarded} writes discarded")
            raise PolicyViolationError(f"Policy denied POST_COMMIT staging: {result.reason} (Rule: {result.rule_id})")

    def _transition(self, new_state: ExecutionState) -> None:
        allowed = self._LEGAL_TRANSITIONS.get(self.state, set())
        if new_state not in allowed:
            # Level-8 E1: Cleanup on phase violation
            if getattr(self.memory, "is_frozen", False):
                try:
                    # unfreeze before rollback; unfreeze should be idempotent
                    try:
                        self.memory.unfreeze()
                    except Exception:
                        logger.exception("Failed to unfreeze memory during phase violation cleanup; continuing rollback attempt.")

                    # Now rollback safely
                    try:
                        self.memory.rollback(reason="Phase Violation")
                    except Exception:
                        logger.exception("Rollback failed during phase violation cleanup.")
                except Exception:
                    logger.exception("Failed to cleanup during phase violation")
            
            # Reset state to IDLE after cleanup
            self.state = ExecutionState.IDLE
            
            raise PhaseViolationError(
                f"Illegal transition: {self.state.name} -> {new_state.name}"
            )
        self.state = new_state

    def _hash_executor_state(self) -> str:
        """
        Compute hash of executor state for ledger entry.
        Used for tamper detection and auditability.
        """
        state_dict = {
            "current_state": self.state.name,
            "run_id": self.run_id,
            "memory_frozen": self.memory.is_frozen,
        }
        state_json = json.dumps(state_dict, sort_keys=True)
        return hashlib.sha256(state_json.encode()).hexdigest()
