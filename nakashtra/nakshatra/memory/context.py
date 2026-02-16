from typing import List, Dict, Any

class SessionContext:
    """
    Level-6 Memory Context.
    Supports freezing (Read-Only Mode) for the Central Executor.
    """
    def __init__(self):
        self._buffer: List[Dict[str, str]] = []
        self._is_frozen: bool = False

    @property
    def is_frozen(self) -> bool:
        """Public read-only access to freeze state."""
        return self._is_frozen

    def freeze(self):
        """Locks memory prevents writes."""
        self._is_frozen = True

    def unfreeze(self):
        """Unlocks memory allows writes."""
        self._is_frozen = False

    def append(self, role: str, content: str):
        """
        Writes to memory. 
        CRITICAL: Raises error if memory is frozen (Executor Invariant).
        """
        if self._is_frozen:
            raise RuntimeError("Memory Violation: Attempted to write to frozen memory.")
        
        entry = {"role": role, "content": content}
        self._buffer.append(entry)

    def get_history(self) -> List[Dict[str, str]]:
        """Returns a copy of the conversation history."""
        return list(self._buffer)

    def reset(self):
        """Clears memory and resets lock."""
        self._buffer = []
        self._is_frozen = False

# Global Singleton instance
session = SessionContext()
