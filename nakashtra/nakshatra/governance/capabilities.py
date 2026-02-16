from enum import Enum, auto

class Capability(str, Enum):
    """
    The finite set of powers available to the system.
    Cognition requests them (implicitly or explicitly).
    Governance grants or denies them.
    """
    # File System
    FS_READ = "FS_READ"     # ls, cat, etc.
    FS_WRITE = "FS_WRITE"   # mkdir, touch, rm, etc.
    
    # Process / System
    PROC_EXEC = "PROC_EXEC" # Running subprocesses
    SYS_INFO = "SYS_INFO"   # whoami, uname, etc.
    
    # Network (Forbidden in Level 2/3, but defined for completeness)
    NET_ACCESS = "NET_ACCESS"
    
    # Meta
    UNKNOWN = "UNKNOWN"
