import pytest
from nakshatra.memory.context import SessionContext

def test_memory_append_and_retrieve():
    ctx = SessionContext()
    ctx.append("user", "Hello")
    
    # FIX: Use get_history()
    history = ctx.get_history()
    
    assert len(history) == 1
    assert history[0]["content"] == "Hello"

def test_memory_read_safety():
    """
    Contract: get_history returns a copy, so modifying it doesn't hurt the DB.
    """
    ctx = SessionContext()
    ctx.append("user", "data")
    
    # FIX: Use get_history()
    view = ctx.get_history()
    view.append({"role": "hacker", "content": "injection"})
    
    # Verify original is untouched
    assert len(ctx.get_history()) == 1

def test_memory_freezing_enforcement():
    """
    Contract: Writing to frozen memory raises RuntimeError.
    """
    ctx = SessionContext()
    ctx.freeze()
    
    assert ctx.is_frozen is True
    
    with pytest.raises(RuntimeError) as exc:
        ctx.append("system", "should fail")
    
    assert "frozen" in str(exc.value)
    
    ctx.unfreeze()
    ctx.append("system", "success")
    assert len(ctx.get_history()) == 1
