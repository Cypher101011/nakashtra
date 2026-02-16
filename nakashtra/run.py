import sys
import os
import uuid
from typing import Dict, Any

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from nakshatra.interface.handler import handle_input
from nakshatra.cognition.llm_generator import LLMGenerator
from nakshatra.cognition.selector import Selector
from nakshatra.runtime.runner import Runner
from nakshatra.config import settings
from nakshatra.memory.context import session

# Core Level-6 Imports
from nakshatra.core.executor import Executor, PhaseViolationError
from nakshatra.core.policy import PolicyEngine, PolicyResult, PolicyDecision, PolicyRule

# --- Concrete Executor Implementation ---
import sys
import os
import uuid
import logging # Import logging

from typing import Dict, Any

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# ... imports ...

# --- NEW: CONFIGURE LOGGING ---
logging.basicConfig(
    filename='nakshatra.log',       # Log to this file
    filemode='a',                   # Append (don't overwrite)
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO              # Capture INFO and above
)
# ------------------------------

from nakshatra.interface.handler import handle_input
# ... rest of the file ...
class NakshatraExecutor(Executor):
    """
    The concrete 'CPU' for the Nakshatra system.
    Wraps the existing Runner logic into the Level-6 strict phase engine.
    """
    def _execute_step(self, payload: Dict[str, Any]) -> Any:
        """
        Implementation of the read-only execution phase.
        """
        # Enforce phase invariant
        if not self.memory.is_frozen:
            raise PhaseViolationError("Memory must be frozen during EXECUTING")

        # Unpack payload
        plan = payload.get("plan")
        decision = payload.get("decision")

        if not plan or not decision:
            raise ValueError("Executor requires 'plan' and 'decision' in payload")

        # Delegate to the existing Runtime layer
        return Runner.run(plan, decision)

# --- Main System Loop ---

def main():
    print("Kali Purush / Nakshatra [Level 6: Governed Kernel]")
    print("Mode: C3 (Sandboxed LLM) + L6 (Central Executor)")
    print(f"Execution Enabled: {settings.EXECUTION_ENABLED}")
    print("Type 'exit' to quit.\n")

    # 1. Initialize Core Components
    # We start with an empty Policy Engine (Implict Allow) for now.
    # In the next phase, we will add rules here.
    policy = PolicyEngine(rules=[]) 
    
    # Initialize the Central Executor with global memory session
    executor = NakshatraExecutor(memory=session, policy_engine=policy)

    session.reset()

    while True:
        try:
            user_text = input(">> ")
            if user_text.lower() in ["exit", "quit"]:
                break

            # PHASE 1: SENSE & RECORD
            # Note: We write to memory directly here (outside executor) because 
            # this is "Sensory Input", not "Execution Output".
            session.append("user", user_text)

            # PHASE 2: THINK (Cognition)
            # This happens OUTSIDE the executor because it is purely generative.
            # The executor is for ACTING.
            
            # A. Normalize Intent
            intent = handle_input(user_text)

            # B. Generate Candidates (LLM)
            candidates = LLMGenerator.generate(intent)
            
            if not candidates:
                print("⚠️  Cognition: LLM produced no valid JSON candidates.")
                continue

            # C. Select Best Valid Plan (Selector + Governance)
            selected_candidate, decision, rejected_log = Selector.select(candidates)

            # Audit Log
            if rejected_log:
                print(f"   (Cognition proposed {len(candidates)} plans. Governance rejected {len(rejected_log)}.)")
                for rej in rejected_log:
                    p_txt = rej['candidate'].plan.steps[0].payload
                    reasons = ", ".join(rej['decision'].reason_codes)
                    print(f"    - Blocked: '{p_txt}' -> {reasons}")

            if not selected_candidate:
                print("❌ Cognition: All proposals were rejected by Governance.")
                continue

            # PHASE 3: ACT (Via Central Executor)
            # We bundle the selected plan and its approval into a task
            task_id = str(uuid.uuid4())[:8]
            payload = {
                "plan": selected_candidate.plan,
                "decision": decision
            }

            # RUN THE KERNEL
            # The executor handles locking, freezing, policy checking, and running.
            exec_result = executor.run(task_id, payload)

            # PHASE 4: FEEDBACK & OUTPUT
            if exec_result.success:
                runner_result = exec_result.output
                
                if runner_result.success:
                    print(f"✅ Executed: {runner_result.reason}")
                    if runner_result.stdout: print(f"   Output: {runner_result.stdout.strip()}")
                elif runner_result.allowed:
                    print(f"⚠️  Simulated/Failed: {runner_result.reason}")
                    if runner_result.stderr: print(f"   Error:  {runner_result.stderr.strip()}")
                else:
                    print(f"❌ Blocked (Runtime): {runner_result.reason}")
            
            elif exec_result.policy_denied:
                print(f"⛔ POLICY BLOCKED: {exec_result.error}")
            
            else:
                print(f"💥 SYSTEM ERROR: {exec_result.error}")
                session.reset() # Safety reset on crash

            session.append("system", "Cycle complete")

        except KeyboardInterrupt:
            print("\nShutting down.")
            break
        except Exception as e:
            print(f"Top Level Error: {e}")

if __name__ == "__main__":
    main()
