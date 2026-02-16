import json
from dataclasses import dataclass, asdict
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
import hashlib

@dataclass
class CognitiveState:
    timestamp: str
    run_id: str
    current_goals: List[str]
    constraints: List[str]
    recent_decisions: List[Dict[str, Any]]
    learned_patterns: List[Dict[str, Any]]
    state_hash: str

class CognitiveMemoryBridge:
    def __init__(self):
        self.state_history: List[CognitiveState] = []
        self.active_goals: List[str] = []
        self.learned_constraints: Dict[str, Any] = {}
        self.decision_patterns: List[Dict[str, Any]] = []
    
    def capture_state(
        self,
        run_id: str,
        goals: List[str],
        constraints: List[str],
        recent_decisions: List[Dict[str, Any]],
    ) -> CognitiveState:
        state_dict = {
            "goals": goals,
            "constraints": constraints,
            "decisions": recent_decisions,
        }
        state_json = json.dumps(state_dict, sort_keys=True)
        state_hash = hashlib.sha256(state_json.encode()).hexdigest()
        
        state = CognitiveState(
            timestamp=datetime.now(timezone.utc).isoformat(),
            run_id=run_id,
            current_goals=goals,
            constraints=constraints,
            recent_decisions=recent_decisions,
            learned_patterns=self.decision_patterns.copy(),
            state_hash=state_hash,
        )
        
        self.state_history.append(state)
        self.active_goals = goals
        self.decision_patterns = recent_decisions.copy()
        
        return state
    
    def retrieve_context(self, query_tags: List[str]) -> Dict[str, Any]:
        if not self.state_history:
            return {
                "goals": [],
                "constraints": {},
                "recent_decisions": [],
                "patterns": [],
            }
        
        latest_state = self.state_history[-1]
        
        return {
            "goals": latest_state.current_goals,
            "constraints": latest_state.constraints,
            "recent_decisions": latest_state.recent_decisions[-5:],
            "patterns": latest_state.learned_patterns,
            "last_state_hash": latest_state.state_hash,
        }
    
    def has_continuity(self) -> bool:
        return len(self.state_history) > 0
    
    def get_decision_trajectory(self, limit: int = 10) -> List[Dict[str, Any]]:
        if not self.state_history:
            return []
        
        trajectory = []
        for state in self.state_history[-limit:]:
            trajectory.extend(state.recent_decisions)
        
        return trajectory[-limit:]
    
    def get_goal_evolution(self) -> List[Dict[str, Any]]:
        evolution = []
        for state in self.state_history:
            evolution.append({
                "timestamp": state.timestamp,
                "goals": state.current_goals,
                "constraints_count": len(state.constraints),
            })
        
        return evolution
