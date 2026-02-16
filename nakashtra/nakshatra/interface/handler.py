from .intent import Intent
from .router import Router

def handle_input(text: str) -> Intent:
    """
    Public Entry Point.
    Converts raw string input into a structured Intent object.
    """
    if not text:
        raise ValueError("Input text cannot be empty.")

    # 1. Normalize
    # FIX: Use split() and join() to collapse multiple spaces into one.
    # "   MKDIR   TeSt   " -> "mkdir test"
    normalized_text = " ".join(text.strip().lower().split())
    
    # 2. Route
    intent_type, route = Router.classify(normalized_text)
    
    # 3. Build Object
    return Intent(
        raw_text=text,
        normalized_text=normalized_text,
        intent_type=intent_type,
        route=route,
        confidence=1.0 
    )
