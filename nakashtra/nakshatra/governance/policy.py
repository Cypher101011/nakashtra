from typing import Set, Dict
from .capabilities import Capability

class Policy:
    """
    Static rules defining legal system states.
    Phase G2: Strict Syntax & Exact Mapping.
    """
    
    # 1. Hard Ceiling
    MAX_CAPABILITIES: Set[Capability] = {
        Capability.FS_READ,
        Capability.FS_WRITE, 
        Capability.SYS_INFO,
        Capability.PROC_EXEC
    }

    # 2. Dangerous Combinations
    FORBIDDEN_COMBINATIONS: Set[frozenset] = {
        frozenset({Capability.FS_WRITE, Capability.NET_ACCESS}),
    }

    # 3. Strict Command Map (Exact Match on First Token)
    # If a command is not here, it confers NO capabilities (and thus fails execution if caps are needed)
    COMMAND_CAPABILITY_MAP: Dict[str, Set[Capability]] = {
        "ls":     {Capability.FS_READ, Capability.PROC_EXEC},
        "mkdir":  {Capability.FS_WRITE, Capability.PROC_EXEC},
        "whoami": {Capability.SYS_INFO, Capability.PROC_EXEC},
        "pwd":    {Capability.FS_READ, Capability.PROC_EXEC},
        # "rm":   Not mapped yet -> effectively blocked
    }

    # 4. Forbidden Syntax (Shell Metacharacters)
    # These imply complex execution flows that Governance cannot easily analyze.
    # We block them entirely in Phase G2.
    FORBIDDEN_SYNTAX: Set[str] = {
        "|",  # Pipe
        ">",  # Redirect Write
        ">>", # Append
        "<",  # Redirect Read
        "&&", # AND Chain
        ";",  # Sequence
        "`",  # Backtick execution
        "$(", # Subshell
        "${", # Variable expansion (strictness)
        "&",  # Background
        "\n", # Multiline injection
    }
