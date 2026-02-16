from typing import Set
from .command_parser import CommandSpec
from .capabilities import Capability
from .policy import Policy

class CapabilityExtractor:
    """
    Phase G2 Extractor.
    Responsibility: Map canonical command to capabilities using Exact Match.
    """

    @staticmethod
    def extract(spec: CommandSpec) -> Set[Capability]:
        # Exact lookup in the policy map
        if spec.command in Policy.COMMAND_CAPABILITY_MAP:
            return Policy.COMMAND_CAPABILITY_MAP[spec.command]
        
        # Unknown commands grant NO power.
        return set()
