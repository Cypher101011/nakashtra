import shlex
from dataclasses import dataclass, field
from typing import List, Optional

@dataclass(frozen=True)
class CommandSpec:
    command: str        # Canonical lowercase command (e.g., "ls")
    args: List[str]     # Tokenized arguments
    raw: str            # Original payload

class ParseError(Exception):
    """Raised when parsing fails or prohibited syntax is detected."""
    pass

class CommandParser:
    """
    Phase G2 Parser.
    Responsibility: Tokenize payload and enforce strict syntax rules.
    """

    # Tokens that trigger immediate rejection (Shell Injection vectors)
    PROHIBITED_TOKENS = {
        "|", ";", "&", "&&", "||", 
        ">", ">>", "<", "<<", 
        "`", "$(", "${", 
        "\n", "\r" # Multiline injection
    }

    @staticmethod
    def parse(payload: str) -> CommandSpec:
        if not payload or not payload.strip():
            raise ParseError("EMPTY_PAYLOAD")

        # 1. Pre-scan for prohibited substrings/chars
        # We scan the raw string first to catch obfuscated attempts
        for token in CommandParser.PROHIBITED_TOKENS:
            if token in payload:
                raise ParseError(f"PROHIBITED_TOKEN: '{token}' detected.")

        try:
            # 2. Tokenize using shlex (POSIX mode handles quotes safely)
            tokens = shlex.split(payload, posix=True)
        except ValueError as e:
            # shlex raises ValueError on unbalanced quotes
            raise ParseError(f"TOKENIZATION_FAILED: {str(e)}")

        if not tokens:
             raise ParseError("EMPTY_PAYLOAD_AFTER_TOKENIZATION")

        # 3. Canonicalize
        # Command is always case-insensitive (ls == LS)
        command = tokens[0].lower()
        args = tokens[1:]

        return CommandSpec(
            command=command,
            args=args,
            raw=payload
        )
