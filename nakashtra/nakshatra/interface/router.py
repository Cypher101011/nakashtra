# kali_purush/interface/router.py
from .intent import IntentType, Route

class Router:
    """
    Determines IntentType and Route based on simple string heuristics.
    """
    
    PLANNING_KEYWORDS = {
        "why", "how", "analyze", "plan", "design", "evaluate", 
        "compare", "strategy", "architecture"
    }
    
    COMMAND_KEYWORDS = {
        "run", "exec", "start", "stop", "touch", "mkdir", "rm", "delete"
    }

    @staticmethod
    def classify(normalized_text: str) -> tuple[IntentType, Route]:
        tokens = set(normalized_text.split())
        
        # Check for Planning requirements first
        if not tokens.isdisjoint(Router.PLANNING_KEYWORDS):
            return IntentType.ANALYSIS, Route.PLAN_REQUIRED
            
        # Check for Commands
        if not tokens.isdisjoint(Router.COMMAND_KEYWORDS):
            return IntentType.COMMAND, Route.PLAN_REQUIRED
            
        # Default to simple question/direct route
        if "?" in normalized_text or "what" in tokens or "who" in tokens:
            return IntentType.QUESTION, Route.DIRECT
            
        return IntentType.UNKNOWN, Route.DIRECT
