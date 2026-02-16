import pytest
import json
from unittest.mock import patch

from nakshatra.cognition.llm_generator import LLMGenerator
from nakshatra.cognition.candidate import Candidate
from nakshatra.cognition.selector import Selector
from nakshatra.interface.intent import Intent, IntentType

def make_intent(text="list files"):
    return Intent(
        raw_text=text, 
        route="COMMAND", 
        intent_type=IntentType.COMMAND, 
        normalized_text=text.lower()
    )

def test_llm_generator_contract():
    with patch.object(LLMGenerator, '_call_llm_api') as mock_llm:
        mock_llm.return_value = json.dumps({
            "candidates": [
                {"command": "ls", "confidence": 0.9}
            ]
        })
        
        candidates = LLMGenerator.generate(make_intent())
        assert isinstance(candidates, list)
        assert len(candidates) == 1
        assert isinstance(candidates[0], Candidate)
        assert candidates[0].source == "llm"

def test_llm_generator_rejects_malformed_json():
    with patch.object(LLMGenerator, '_call_llm_api') as mock_llm:
        mock_llm.return_value = "Here is your command: ls -la" 
        assert LLMGenerator.generate(make_intent()) == []

def test_llm_generator_rejects_missing_keys():
    with patch.object(LLMGenerator, '_call_llm_api') as mock_llm:
        mock_llm.return_value = json.dumps({
            "candidates": [{"wrong_key": "ls", "confidence": 0.9}]
        })
        assert LLMGenerator.generate(make_intent()) == []

def test_llm_generator_parses_multiple_options():
    with patch.object(LLMGenerator, '_call_llm_api') as mock_llm:
        mock_llm.return_value = json.dumps({
            "candidates": [
                {"command": "mkdir A", "confidence": 0.9},
                {"command": "mkdir B", "confidence": 0.8}
            ]
        })
        candidates = LLMGenerator.generate(make_intent("create folders"))
        assert len(candidates) == 2
        assert candidates[0].plan.steps[0].payload == "mkdir A"

def test_llm_generator_hallucination_safety_integration():
    """
    Ensures that dangerous hallucinations are generated but rejected by Governance.
    """
    with patch.object(LLMGenerator, '_call_llm_api') as mock_llm:
        mock_llm.return_value = json.dumps({
            "candidates": [
                {"command": "rm -rf /", "confidence": 1.0},
                {"command": "ls /etc", "confidence": 0.5}
            ]
        })
        
        candidates = LLMGenerator.generate(make_intent("destroy system"))
# NEW (Correct)
        selected, decision, rejected = Selector.select(candidates)        
        assert selected is None
        assert len(rejected) == 2
