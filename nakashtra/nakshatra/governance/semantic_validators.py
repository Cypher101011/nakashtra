from typing import List, Tuple
from .command_parser import CommandSpec

def _validate_path_safety(path: str) -> List[str]:
    """
    Core G3 Rule: Paths must be strictly relative.
    No absolute paths ('/etc').
    No traversal ('..').
    """
    reasons = []
    
    # 1. Traversal Check
    # We split by / to ensure we catch '..' segments specifically
    parts = path.split("/")
    if ".." in parts:
        reasons.append(f"PATH_TRAVERSAL_DETECTED: '{path}' contains '..'")
    
    # 2. Absolute Path Check
    # In Phase G3, we strictly deny absolute paths to force sandbox hygiene.
    # (Future G4 might allow specific prefixes like /tmp, but for now, simple is safe).
    if path.startswith("/"):
        reasons.append(f"ABSOLUTE_PATH_DENIED: '{path}'")
    
    return reasons

def validate_ls(spec: CommandSpec) -> Tuple[bool, List[str]]:
    reasons = []
    for arg in spec.args:
        # Ignore flags (heuristic: starts with -)
        if arg.startswith("-"): 
            continue
        reasons.extend(_validate_path_safety(arg))
    return (len(reasons) == 0, reasons)

def validate_mkdir(spec: CommandSpec) -> Tuple[bool, List[str]]:
    reasons = []
    if not spec.args:
        return False, ["MISSING_ARGUMENTS"]
    
    for arg in spec.args:
        if arg.startswith("-"): 
            continue
        reasons.extend(_validate_path_safety(arg))
    return (len(reasons) == 0, reasons)

def validate_whoami(spec: CommandSpec) -> Tuple[bool, List[str]]:
    # Strict: whoami takes NO arguments.
    if spec.args:
        return False, [f"UNEXPECTED_ARGUMENTS: 'whoami' takes 0 args, got {len(spec.args)}"]
    return True, []

# Registry of Semantic Rules
VALIDATOR_MAP = {
    "ls": validate_ls,
    "mkdir": validate_mkdir,
    "whoami": validate_whoami,
    "pwd": lambda s: (True, []), # pwd is safe with or without args usually, but let's be permissive
}
