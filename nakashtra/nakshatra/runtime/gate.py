from nakshatra.governance.verdict import GovernanceDecision
from nakshatra.config import settings

class ExecutionGate:
    """
    Final permission check.
    Adapted for GovernanceDecision contract.
    """

    @staticmethod
    def check_clearance(decision: GovernanceDecision) -> tuple[bool, str]:
        # 1. Governance Authority
        if not decision.approved:
            return False, f"Governance Denied: {decision.describe_failure()}"

        # 2. Global Kill-switch
        if not settings.EXECUTION_ENABLED:
            return False, "Execution globally disabled."

        return True, "Authorized."
