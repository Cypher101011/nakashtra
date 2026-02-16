from typing import List, Tuple, Optional, Dict, Any
from .candidate import Candidate
from nakshatra.governance.screener import screen_plan
from nakshatra.governance.verdict import GovernanceDecision

class Selector:
    """
    Phase C1/C3/C4 Selector.
    Responsibility: Select the best valid Plan from a list of Candidates.
    Constraint: MUST consult Governance for validity.
    """

    @staticmethod
    def select(candidates: List[Candidate]) -> Tuple[Optional[Candidate], Optional[GovernanceDecision], List[Dict[str, Any]]]:
        """
        Filters candidates through Governance and picks the best valid one.
        Returns: (Selected_Candidate, Its_Decision, List_of_Rejected_Candidates_With_Reasons)
        """
        approved_log = []
        rejected_log = []

        # 1. Screen ALL candidates
        for cand in candidates:
            decision = screen_plan(cand.plan)
            
            entry = {
                "candidate": cand,
                "decision": decision
            }

            if decision.approved:
                approved_log.append(entry)
            else:
                rejected_log.append(entry)

        # 2. Select the Best Valid
        if approved_log:
            best_entry = approved_log[0]
            # Level-6 Update: Return the Decision object too
            return best_entry["candidate"], best_entry["decision"], rejected_log
        
        return None, None, rejected_log
