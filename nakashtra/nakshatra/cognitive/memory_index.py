import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple, Any
from enum import Enum
import uuid

class IntentType(Enum):
    DECISION = "decision"
    CONSTRAINT = "constraint"
    PATTERN = "pattern"
    OUTCOME = "outcome"
    RULE = "rule"
    VIOLATION = "violation"

@dataclass
class Intent:
    intent_id: str
    intent_type: IntentType
    semantic_hash: str
    created_at: str
    accessed_at: str
    relevance_score: float = 1.0
    decay_factor: float = 0.95
    access_count: int = 0
    
    def is_expired(self, days: int = 30) -> bool:
        created = datetime.fromisoformat(self.created_at)
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        return created < cutoff
    
    def get_weight(self) -> float:
        created = datetime.fromisoformat(self.created_at)
        accessed = datetime.fromisoformat(self.accessed_at)
        now = datetime.now(timezone.utc)
        
        time_decay = self.decay_factor ** ((now - accessed).total_seconds() / 86400)
        access_weight = 1.0 + (self.access_count * 0.1)
        
        return self.relevance_score * time_decay * access_weight

@dataclass
class MemoryEntry:
    entry_id: str
    intent_id: str
    content: Dict[str, Any]
    semantic_tags: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    importance: float = 0.5

class IntentIndexedMemory:
    def __init__(self):
        self.intents: Dict[str, Intent] = {}
        self.entries: Dict[str, List[MemoryEntry]] = {}
        self.semantic_index: Dict[str, List[str]] = {}
        self.access_history: Dict[str, List[str]] = []
    
    def create_intent(
        self,
        intent_type: IntentType,
        content: Dict[str, Any],
        semantic_tags: Optional[List[str]] = None,
    ) -> Intent:
        semantic_hash = self._compute_semantic_hash(content)
        intent_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        
        intent = Intent(
            intent_id=intent_id,
            intent_type=intent_type,
            semantic_hash=semantic_hash,
            created_at=now,
            accessed_at=now,
            relevance_score=1.0,
        )
        
        self.intents[intent_id] = intent
        
        if intent_id not in self.entries:
            self.entries[intent_id] = []
        
        entry = MemoryEntry(
            entry_id=str(uuid.uuid4()),
            intent_id=intent_id,
            content=content,
            semantic_tags=semantic_tags or [],
            created_at=now,
            importance=1.0,
        )
        
        self.entries[intent_id].append(entry)
        
        for tag in (semantic_tags or []):
            if tag not in self.semantic_index:
                self.semantic_index[tag] = []
            self.semantic_index[tag].append(intent_id)
        
        return intent
    
    def recall(
        self,
        semantic_tags: List[str],
        limit: int = 5,
    ) -> List[Tuple[Intent, MemoryEntry]]:
        candidate_ids = set()
        for tag in semantic_tags:
            if tag in self.semantic_index:
                candidate_ids.update(self.semantic_index[tag])
        
        results = []
        for intent_id in candidate_ids:
            intent = self.intents[intent_id]
            intent.accessed_at = datetime.now(timezone.utc).isoformat()
            intent.access_count += 1
            
            if intent_id in self.entries:
                for entry in self.entries[intent_id]:
                    results.append((intent, entry))
        
        results.sort(key=lambda x: x[0].get_weight(), reverse=True)
        return results[:limit]
    
    def decay(self):
        now = datetime.now(timezone.utc)
        for intent_id, intent in list(self.intents.items()):
            if intent.is_expired():
                if intent_id in self.entries:
                    del self.entries[intent_id]
                del self.intents[intent_id]
                
                for tag, ids in self.semantic_index.items():
                    if intent_id in ids:
                        ids.remove(intent_id)
    
    def _compute_semantic_hash(self, content: Dict[str, Any]) -> str:
        content_json = json.dumps(content, sort_keys=True)
        return hashlib.sha256(content_json.encode()).hexdigest()
    
    def get_stats(self) -> Dict[str, Any]:
        return {
            "total_intents": len(self.intents),
            "total_entries": sum(len(v) for v in self.entries.values()),
            "semantic_tags": len(self.semantic_index),
            "avg_access_count": sum(i.access_count for i in self.intents.values()) / max(len(self.intents), 1),
        }
