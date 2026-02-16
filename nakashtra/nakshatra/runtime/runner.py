from nakshatra.cognition.plan import Plan, ActionType
from nakshatra.governance.verdict import GovernanceDecision # Updated import
from nakshatra.runtime.gate import ExecutionGate
from nakshatra.runtime.executor import RuntimeExecutor
from nakshatra.runtime.result import ExecutionResult

class Runner:
    @staticmethod
    def run(plan: Plan, decision: GovernanceDecision) -> ExecutionResult:
        # 1. AUTHORITY CHECK
        is_allowed, reason = ExecutionGate.check_clearance(decision)

        if not is_allowed:
            blocked = [step.step_id for step in plan.steps]
            return ExecutionResult(
                success=False,
                allowed=False,
                reason=reason,
                executed_steps=[],
                blocked_steps=blocked
            )
        
        # ... (rest of logic remains identical) ...
        # 2. SELECT STEP
        target_step = None
        for step in plan.steps:
            if step.action_type == ActionType.PROPOSE_OPERATION:
                target_step = step
                break
        
        if not target_step:
             return ExecutionResult(
                success=False,
                allowed=True,
                reason="No executable steps in plan.",
                executed_steps=[],
                blocked_steps=[]
            )

        # 3. MECHANISM
        return RuntimeExecutor.execute_step(plan, target_step)
