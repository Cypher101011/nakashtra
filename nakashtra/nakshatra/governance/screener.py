from typing import Set, List
from .verdict import GovernanceDecision
from .policy import Policy
from .capabilities import Capability
from nakshatra.cognition.plan import Plan, ActionType

# NEW IMPORTS
from .command_parser import CommandParser, ParseError
from .step_validator import StepValidator
from .capability_extractor import CapabilityExtractor

def screen_plan(plan: Plan) -> GovernanceDecision:
    """
    Phase G2 Screener.
    Orchestrates Parsing -> Validation -> Extraction -> Policy.
    """
    all_caps = set()
    denied_steps = []
    reasons = []

    for step in plan.steps:
        # Only govern Operations
        if step.action_type != ActionType.PROPOSE_OPERATION:
            continue

        # 1. PARSE & SYNTAX CHECK
        try:
            spec = CommandParser.parse(step.payload)
        except ParseError as e:
            denied_steps.append(step.step_id)
            reasons.append(f"Step {step.step_id} PARSE_ERROR: {str(e)}")
            continue

        # 2. VALIDATION (Limits)
        is_valid, validation_errors = StepValidator.validate(spec)
        if not is_valid:
            denied_steps.append(step.step_id)
            reasons.extend([f"Step {step.step_id}: {err}" for err in validation_errors])
            continue

        # 3. EXTRACTION
        step_caps = CapabilityExtractor.extract(spec)
        
        # In G2, if a command maps to NO capabilities (empty set), 
        # it is either safe/useless or unknown.
        # Policy: If we don't know it, we deny it to be safe.
        if not step_caps:
            # Check if it's an explicit "safe" command that just needs no caps? 
            # For now, if it's not in the map, it's blocked.
            denied_steps.append(step.step_id)
            reasons.append(f"Step {step.step_id} UNKNOWN_COMMAND: '{spec.command}'")
            continue

        all_caps.update(step_caps)

    # 4. POLICY CHECKS (Ceilings & Combos)
    
    # Ceiling
    if not all_caps.issubset(Policy.MAX_CAPABILITIES):
        forbidden = all_caps - Policy.MAX_CAPABILITIES
        reasons.append(f"CAPABILITY_CEILING_VIOLATION: {forbidden}")
        return GovernanceDecision(False, denied_steps, forbidden, reasons)

    # Combinations
    for combo in Policy.FORBIDDEN_COMBINATIONS:
        if combo.issubset(all_caps):
            reasons.append(f"FORBIDDEN_COMBINATION: {combo}")
            return GovernanceDecision(False, denied_steps, combo, reasons)

    # 5. FINAL VERDICT
    if denied_steps:
        return GovernanceDecision(False, denied_steps, set(), reasons)

    return GovernanceDecision(True, [], set(), ["Plan Compliant (G2 Strict)"])
