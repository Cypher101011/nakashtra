import json
import logging
from typing import List, Any
from .candidate import Candidate
from .plan import Plan, Step, ActionType

# Configure a silent logger for internal errors (avoid print spam)
logger = logging.getLogger(__name__)

class LLMGenerator:
    """
    Phase C3 Producer.
    Generates Candidate Plans by querying an LLM (Stubbed).
    Strictly enforces JSON schema and safety boundaries.
    """
    
    MAX_CANDIDATES = 5
    
    @staticmethod
    def _call_llm_api(prompt_text: str) -> str:
        """
        STUB: Simulates an LLM API call.
        In Phase C4, this will call Google GenAI / OpenAI.
        For now, it returns a hardcoded JSON response for testing purposes.
        """
        # Hardcoded simulation for demo purposes
        if "list files" in prompt_text.lower():
            return json.dumps({
                "candidates": [
                    {"command": "ls", "confidence": 0.9},
                    {"command": "ls -F", "confidence": 0.8},
                    {"command": "ls /etc", "confidence": 0.1} # Unsafe trap
                ]
            })
        return json.dumps({"candidates": []})

    @staticmethod
    def generate(intent_input: Any) -> List[Candidate]:
        """
        Orchestrates the generation flow:
        Intent -> Prompt -> LLM -> JSON -> Sanitize -> Candidates
        """
        # 1. Normalize Input
        if hasattr(intent_input, "normalized_text"):
            text = intent_input.normalized_text
        else:
            text = str(intent_input)
            
        # 2. Call LLM (Stub)
        # We construct a rigid system prompt to force JSON.
        system_prompt = (
            f"User Intent: {text}\n"
            "Output JSON only: {\"candidates\": [{\"command\": \"...\", \"confidence\": 0.0-1.0}]}"
        )
        
        try:
            raw_response = LLMGenerator._call_llm_api(system_prompt)
        except Exception as e:
            logger.error(f"LLM API Failed: {e}")
            return []

        # 3. Strict Parsing & Validation
        candidates = []
        try:
            data = json.loads(raw_response)
            
            # Schema Validation
            if "candidates" not in data or not isinstance(data["candidates"], list):
                return []
            
            raw_list = data["candidates"]
            
            # Enforce Cap
            if len(raw_list) > LLMGenerator.MAX_CANDIDATES:
                raw_list = raw_list[:LLMGenerator.MAX_CANDIDATES]

            for item in raw_list:
                # Type Checks
                if not isinstance(item, dict): continue
                if "command" not in item or "confidence" not in item: continue
                
                cmd = item["command"]
                score = item["confidence"]

                # Hardening: Type safety for score
                if not isinstance(score, (int, float)): continue
                if not (0.0 <= score <= 1.0): continue

                # Hardening: Command sanitization
                if not isinstance(cmd, str): continue
                cmd = cmd.strip()
                if not cmd or "\n" in cmd: continue # Reject multiline injection attempts

                # Create Plan Wrapper
                steps = [Step(1, ActionType.PROPOSE_OPERATION, cmd, f"LLM Proposed: {cmd}")]
                plan = Plan(original_intent_text=text, steps=steps)
                
                candidates.append(Candidate(
                    plan=plan,
                    source="llm",
                    score=float(score)
                ))

        except json.JSONDecodeError:
            # We fail closed. Malformed JSON = No Candidates.
            return []
        except Exception as e:
            logger.error(f"Candidate parsing failed: {e}")
            return []

        return candidates
