# kali_purush/memory/store.py
from typing import List
from datetime import datetime
from .models import MemoryTrace, MemoryType

class MemoryStore:
    """
    A simple ephemeral storage engine.
    In V2, this is replaced by SQLite or a Vector DB.
    """
    
    def __init__(self):
        self._traces: List[MemoryTrace] = []

    def add(self, mem_type: MemoryType, content: str, metadata: dict = None):
        trace = MemoryTrace(
            timestamp=datetime.now(),
            mem_type=mem_type,
            content=content,
            metadata=metadata or {}
        )
        self._traces.append(trace)

    def get_recent(self, limit: int = 5) -> List[MemoryTrace]:
        """
        Retrieve the last N interactions for context.
        """
        return self._traces[-limit:]

    def get_all_as_text(self) -> str:
        """
        Helper to flatten memory into a prompt-friendly string.
        """
        buffer = []
        for m in self._traces:
            buffer.append(f"[{m.timestamp.strftime('%H:%M:%S')}][{m.mem_type.name}] {m.content}")
        return "\n".join(buffer)
