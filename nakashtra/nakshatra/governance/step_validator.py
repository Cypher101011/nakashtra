from typing import List, Tuple
from .command_parser import CommandSpec
# FIX: Import the new semantic map
from .semantic_validators import VALIDATOR_MAP

class StepValidator:
    """
    Phase G3 Validator.
    Responsibility: Enforce Structural Limits AND Semantic Safety.
    """
    
    MAX_ARGS = 8
    MAX_ARG_LENGTH = 256

    @staticmethod
    def validate(spec: CommandSpec) -> Tuple[bool, List[str]]:
        reasons = []

        # 1. Structural Limits (G2)
        if len(spec.args) > StepValidator.MAX_ARGS:
            reasons.append(f"MAX_ARGS_EXCEEDED: Limit {StepValidator.MAX_ARGS}, Got {len(spec.args)}")

        for i, arg in enumerate(spec.args):
            if len(arg) > StepValidator.MAX_ARG_LENGTH:
                reasons.append(f"MAX_ARG_LENGTH_EXCEEDED (Arg {i+1})")

        if reasons:
            return False, reasons
        
        # 2. Semantic Validation (G3)
        # If we have a specific validator for this command, run it.
        if spec.command in VALIDATOR_MAP:
            validator = VALIDATOR_MAP[spec.command]
            is_semantically_valid, sem_reasons = validator(spec)
            
            if not is_semantically_valid:
                # We prefix with SEMANTIC_VIOLATION for clarity in logs/tests
                reasons.extend([f"SEMANTIC_VIOLATION: {r}" for r in sem_reasons])

        # If a command is NOT in the map, it passes validation here 
        # (but will likely fail Capability Extraction later if it's unknown).

        if reasons:
            return False, reasons

        return True, []
