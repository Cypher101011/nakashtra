import pytest
from nakshatra.cognitive.memory_index import IntentIndexedMemory, IntentType
from datetime import datetime, timedelta, timezone

def test_create_intent():
    memory = IntentIndexedMemory()
    intent = memory.create_intent(
        intent_type=IntentType.DECISION,
        content={"action": "approve", "reason": "valid"},
        semantic_tags=["policy", "approval"],
    )
    
    assert intent.intent_id is not None
    assert intent.intent_type == IntentType.DECISION
    assert intent.relevance_score == 1.0
    assert memory.intents[intent.intent_id] == intent

def test_recall_by_semantic_tags():
    memory = IntentIndexedMemory()
    
    memory.create_intent(
        intent_type=IntentType.DECISION,
        content={"value": 1},
        semantic_tags=["decision", "important"],
    )
    
    memory.create_intent(
        intent_type=IntentType.PATTERN,
        content={"value": 2},
        semantic_tags=["pattern"],
    )
    
    results = memory.recall(["decision"], limit=5)
    assert len(results) == 1
    assert results[0][1].content["value"] == 1

def test_memory_decay():
    memory = IntentIndexedMemory()
    
    old_intent = memory.create_intent(
        intent_type=IntentType.DECISION,
        content={"old": True},
        semantic_tags=["old"],
    )
    
    old_intent.created_at = (
        datetime.now(timezone.utc) - timedelta(days=40)
    ).isoformat()
    
    memory.decay()
    
    assert old_intent.intent_id not in memory.intents

def test_weight_calculation():
    memory = IntentIndexedMemory()
    intent = memory.create_intent(
        intent_type=IntentType.DECISION,
        content={"value": 1},
        semantic_tags=["test"],
    )
    
    initial_weight = intent.get_weight()
    assert initial_weight > 0
    
    intent.access_count = 5
    increased_weight = intent.get_weight()
    assert increased_weight > initial_weight

def test_get_stats():
    memory = IntentIndexedMemory()
    
    memory.create_intent(
        intent_type=IntentType.DECISION,
        content={"value": 1},
        semantic_tags=["tag1"],
    )
    
    memory.create_intent(
        intent_type=IntentType.PATTERN,
        content={"value": 2},
        semantic_tags=["tag2", "tag3"],
    )
    
    stats = memory.get_stats()
    assert stats["total_intents"] == 2
    assert stats["semantic_tags"] >= 2
