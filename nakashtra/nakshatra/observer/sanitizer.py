"""
Observation Sanitizer
=====================

Redacts PII, secrets, and sensitive data from observations before storage.
All redactions are deterministic and auditable.
"""

import hashlib
import re
import logging
from typing import Dict, Any, List, Set, Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# Common PII/secret field patterns
DEFAULT_REDACT_PATTERNS = [
    r".*password.*",
    r".*secret.*",
    r".*token.*",
    r".*api[_-]?key.*",
    r".*auth.*",
    r".*credential.*",
    r".*ssn.*",
    r".*social[_-]?security.*",
    r".*credit[_-]?card.*",
    r".*cvv.*",
]

# Email pattern
EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')

# Phone pattern (simple US format)
PHONE_PATTERN = re.compile(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b')


@dataclass
class RedactionRule:
    """Configuration for a redaction rule."""
    pattern: str  # Regex pattern for field names
    action: str  # "redact", "hash", "truncate"
    replacement: Optional[str] = None  # Custom replacement token
    preserve_length: bool = False  # Preserve string length with asterisks


@dataclass
class SanitizationConfig:
    """Configuration for sanitization."""
    producer_id: str
    redact_patterns: List[str] = field(default_factory=lambda: DEFAULT_REDACT_PATTERNS.copy())
    custom_rules: List[RedactionRule] = field(default_factory=list)
    detect_pii: bool = True  # Auto-detect emails, phones, etc.
    max_string_length: int = 10000  # Truncate long strings
    max_collection_size: int = 100  # Truncate large lists/dicts
    hash_algorithm: str = "sha256"
    
    def __post_init__(self):
        # Compile patterns
        self._compiled_patterns = [
            re.compile(p, re.IGNORECASE) for p in self.redact_patterns
        ]


class Sanitizer:
    """
    Sanitizes observations by redacting sensitive data.
    
    Design principles:
    - Deterministic: same input always produces same output
    - Auditable: log all redactions
    - Configurable: per-producer rules
    - Safe by default: redact known PII patterns
    """
    
    def __init__(self, config: SanitizationConfig):
        self.config = config
        self._redaction_count = 0
        logger.info(
            f"Sanitizer initialized for {config.producer_id}: "
            f"{len(config.redact_patterns)} patterns"
        )
    
    def sanitize(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitize observation payload.
        
        Args:
            payload: Raw observation payload
            
        Returns:
            Sanitized payload
        """
        # Deep copy to avoid mutation
        import copy
        sanitized = copy.deepcopy(payload)
        
        # Sanitize inputs
        if "inputs" in sanitized and sanitized["inputs"]:
            sanitized["inputs"] = self._sanitize_dict(
                sanitized["inputs"], path="inputs"
            )
        
        # Sanitize outputs
        if "outputs" in sanitized and sanitized["outputs"]:
            sanitized["outputs"] = self._sanitize_dict(
                sanitized["outputs"], path="outputs"
            )
        
        # Sanitize state snapshots
        for state_field in ["state_before", "state_after"]:
            if state_field in sanitized and sanitized[state_field]:
                sanitized[state_field] = self._sanitize_dict(
                    sanitized[state_field], path=state_field
                )
        
        return sanitized
    
    def _sanitize_dict(
        self,
        obj: Dict[str, Any],
        path: str = ""
    ) -> Dict[str, Any]:
        """Recursively sanitize dictionary."""
        result = {}
        
        for key, value in obj.items():
            field_path = f"{path}.{key}" if path else key
            
            # Check if key matches redaction pattern
            if self._should_redact_field(key):
                result[key] = self._redact_value(value, key, field_path)
                self._log_redaction(field_path, "pattern_match")
            elif isinstance(value, dict):
                result[key] = self._sanitize_dict(value, field_path)
            elif isinstance(value, list):
                result[key] = self._sanitize_list(value, field_path)
            elif isinstance(value, str):
                result[key] = self._sanitize_string(value, field_path)
            else:
                result[key] = value
        
        # Truncate if too large
        if len(result) > self.config.max_collection_size:
            logger.warning(
                f"Truncating dict at {path}: "
                f"{len(result)} → {self.config.max_collection_size}"
            )
            result = dict(list(result.items())[:self.config.max_collection_size])
            result["__truncated__"] = True
        
        return result
    
    def _sanitize_list(self, obj: List[Any], path: str) -> List[Any]:
        """Recursively sanitize list."""
        result = []
        
        for i, item in enumerate(obj):
            item_path = f"{path}[{i}]"
            
            if isinstance(item, dict):
                result.append(self._sanitize_dict(item, item_path))
            elif isinstance(item, list):
                result.append(self._sanitize_list(item, item_path))
            elif isinstance(item, str):
                result.append(self._sanitize_string(item, item_path))
            else:
                result.append(item)
        
        # Truncate if too large
        if len(result) > self.config.max_collection_size:
            logger.warning(
                f"Truncating list at {path}: "
                f"{len(result)} → {self.config.max_collection_size}"
            )
            result = result[:self.config.max_collection_size]
            result.append("__truncated__")
        
        return result
    
    def _sanitize_string(self, value: str, path: str) -> str:
        """Sanitize string value."""
        # Truncate if too long
        if len(value) > self.config.max_string_length:
            logger.warning(
                f"Truncating string at {path}: "
                f"{len(value)} → {self.config.max_string_length}"
            )
            value = value[:self.config.max_string_length] + "..."
        
        # Detect PII if enabled
        if self.config.detect_pii:
            # Redact emails
            if EMAIL_PATTERN.search(value):
                value = EMAIL_PATTERN.sub("__EMAIL_REDACTED__", value)
                self._log_redaction(path, "email_detected")
            
            # Redact phone numbers
            if PHONE_PATTERN.search(value):
                value = PHONE_PATTERN.sub("__PHONE_REDACTED__", value)
                self._log_redaction(path, "phone_detected")
        
        return value
    
    def _should_redact_field(self, field_name: str) -> bool:
        """Check if field name matches redaction pattern."""
        for pattern in self.config._compiled_patterns:
            if pattern.match(field_name):
                return True
        return False
    
    def _redact_value(
        self,
        value: Any,
        field_name: str,
        path: str
    ) -> Any:
        """
        Redact a value based on configuration.
        
        Args:
            value: Value to redact
            field_name: Name of field
            path: Path to field
            
        Returns:
            Redacted value
        """
        # Find applicable custom rule
        for rule in self.config.custom_rules:
            if re.match(rule.pattern, field_name, re.IGNORECASE):
                if rule.action == "hash":
                    return self._hash_value(value)
                elif rule.action == "truncate":
                    return self._truncate_value(value)
                elif rule.replacement:
                    return rule.replacement
        
        # Default: redact with standard token
        if isinstance(value, str):
            if self.config.custom_rules:
                # Check for preserve_length
                for rule in self.config.custom_rules:
                    if re.match(rule.pattern, field_name, re.IGNORECASE):
                        if rule.preserve_length:
                            return "*" * len(value)
            return "__REDACTED__"
        else:
            return f"__REDACTED__{type(value).__name__}__"
    
    def _hash_value(self, value: Any) -> str:
        """Hash value deterministically."""
        value_str = str(value)
        h = hashlib.new(self.config.hash_algorithm)
        h.update(value_str.encode("utf-8"))
        return f"__HASH_{self.config.hash_algorithm}__:{h.hexdigest()[:16]}"
    
    def _truncate_value(self, value: Any) -> Any:
        """Truncate value to safe length."""
        if isinstance(value, str):
            return value[:50] + "..." if len(value) > 50 else value
        return value
    
    def _log_redaction(self, path: str, reason: str):
        """Log redaction for audit trail."""
        self._redaction_count += 1
        logger.debug(
            f"Redacted field: {path} (reason: {reason}, "
            f"producer: {self.config.producer_id})"
        )
    
    def get_stats(self) -> Dict[str, Any]:
        """Get sanitization statistics."""
        return {
            "producer_id": self.config.producer_id,
            "total_redactions": self._redaction_count,
            "patterns": len(self.config.redact_patterns),
            "custom_rules": len(self.config.custom_rules),
        }


def create_default_sanitizer(producer_id: str) -> Sanitizer:
    """Create sanitizer with default safe configuration."""
    config = SanitizationConfig(
        producer_id=producer_id,
        detect_pii=True,
    )
    return Sanitizer(config)
