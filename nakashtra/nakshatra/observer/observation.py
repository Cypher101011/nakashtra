"""
Observation Data Model
======================

Canonical observation representation with deterministic ID generation.
Observations are immutable ground truth - no inference, no reasoning.
"""

import json
import hashlib
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from enum import Enum


class ObservationKind(Enum):
    """Types of observations - what we can perceive."""
    FUNCTION_CALL = "function_call"
    FUNCTION_RETURN = "function_return"
    EXCEPTION = "exception"
    STATE_CHANGE = "state_change"
    RESOURCE_USAGE = "resource_usage"
    CUSTOM = "custom"


@dataclass
class Provenance:
    """
    Provenance for audit trail.
    Immutable record of where observation came from.
    """
    producer_id: str  # host:process:thread
    observer_version: str
    ingest_seq: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "producer_id": self.producer_id,
            "observer_version": self.observer_version,
            "ingest_seq": self.ingest_seq,
        }


@dataclass
class Observation:
    """
    Canonical observation - immutable ground truth about what happened.
    
    CRITICAL: This is PURE PERCEPTION. No inference, no reasoning, no
    abstraction. Just facts about what was observed.
    
    The observation_id is deterministic based on canonical payload.
    """
    # Required fields
    observation_id: str
    schema_version: str
    kind: ObservationKind
    subject: str  # what is being observed
    event: str  # what happened
    timestamp_utc: str  # ISO 8601
    monotonic_ns: int  # for ordering
    source: str  # source system
    provenance: Provenance
    confidence: float = 1.0
    
    # Optional fields
    inputs: Optional[Dict[str, Any]] = None
    outputs: Optional[Dict[str, Any]] = None
    state_before: Optional[Dict[str, Any]] = None
    state_after: Optional[Dict[str, Any]] = None
    duration_ns: Optional[int] = None
    call_stack: Optional[List[str]] = None
    trace_id: Optional[str] = None
    tags: Optional[Dict[str, str]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        result = {
            "observation_id": self.observation_id,
            "schema_version": self.schema_version,
            "kind": self.kind.value,
            "subject": self.subject,
            "event": self.event,
            "timestamp_utc": self.timestamp_utc,
            "monotonic_ns": self.monotonic_ns,
            "source": self.source,
            "confidence": self.confidence,
            "provenance": self.provenance.to_dict(),
        }
        
        # Add optional fields if present
        if self.inputs is not None:
            result["inputs"] = self.inputs
        if self.outputs is not None:
            result["outputs"] = self.outputs
        if self.state_before is not None:
            result["state_before"] = self.state_before
        if self.state_after is not None:
            result["state_after"] = self.state_after
        if self.duration_ns is not None:
            result["duration_ns"] = self.duration_ns
        if self.call_stack is not None:
            result["call_stack"] = self.call_stack
        if self.trace_id is not None:
            result["trace_id"] = self.trace_id
        if self.tags is not None:
            result["tags"] = self.tags
        
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Observation':
        """Create observation from dictionary."""
        provenance = Provenance(**data["provenance"])
        kind = ObservationKind(data["kind"])
        
        return cls(
            observation_id=data["observation_id"],
            schema_version=data["schema_version"],
            kind=kind,
            subject=data["subject"],
            event=data["event"],
            timestamp_utc=data["timestamp_utc"],
            monotonic_ns=data["monotonic_ns"],
            source=data["source"],
            provenance=provenance,
            confidence=data.get("confidence", 1.0),
            inputs=data.get("inputs"),
            outputs=data.get("outputs"),
            state_before=data.get("state_before"),
            state_after=data.get("state_after"),
            duration_ns=data.get("duration_ns"),
            call_stack=data.get("call_stack"),
            trace_id=data.get("trace_id"),
            tags=data.get("tags"),
        )


def canonicalize(obj: Dict[str, Any]) -> bytes:
    """
    Produce canonical bytes for deterministic hashing.
    
    Rules:
    - Sorted keys
    - Compact JSON (no whitespace)
    - Deterministic number/boolean formats
    - UTF-8 encoding
    
    Args:
        obj: Dictionary to canonicalize
        
    Returns:
        Canonical byte representation
    """
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def compute_observation_id(payload_bytes: bytes, provenance_string: str) -> str:
    """
    Compute deterministic observation ID.
    
    Args:
        payload_bytes: Canonical bytes of observation payload
        provenance_string: String representation of provenance
        
    Returns:
        64-character hex string (SHA256)
    """
    h = hashlib.sha256()
    h.update(payload_bytes)
    h.update(provenance_string.encode("utf-8"))
    return h.hexdigest()


def make_observation(
    kind: ObservationKind,
    subject: str,
    event: str,
    producer_id: str,
    observer_version: str = "observer.v1",
    inputs: Optional[Dict[str, Any]] = None,
    outputs: Optional[Dict[str, Any]] = None,
    state_before: Optional[Dict[str, Any]] = None,
    state_after: Optional[Dict[str, Any]] = None,
    duration_ns: Optional[int] = None,
    call_stack: Optional[List[str]] = None,
    trace_id: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
    provenance_dict: Optional[Dict[str, Any]] = None,
) -> Observation:
    """
    Factory function to create observation with automatic ID generation.
    
    Args:
        kind: Type of observation
        subject: What is being observed
        event: What happened
        producer_id: ID of producer
        observer_version: Version of observer
        inputs: Input parameters
        outputs: Output values
        state_before: State before event
        state_after: State after event
        duration_ns: Duration in nanoseconds
        call_stack: Call stack trace
        trace_id: Distributed trace ID
        tags: Metadata tags
        provenance_dict: Optional pre-built provenance
        
    Returns:
        Observation with deterministic ID
    """
    # Capture timestamps
    ts = datetime.now(timezone.utc).isoformat()
    mono = time.monotonic_ns()
    
    # Extract source from producer_id
    source = producer_id.split(":")[0] if ":" in producer_id else producer_id
    
    # Create provenance
    if provenance_dict:
        provenance = Provenance(**provenance_dict)
    else:
        provenance = Provenance(
            producer_id=producer_id,
            observer_version=observer_version,
            ingest_seq=int(mono % (10**9)),  # Use monotonic as seq
        )
    
    # Build payload for ID generation (without observation_id)
    payload = {
        "schema_version": "obs.v1",
        "kind": kind.value,
        "subject": subject,
        "event": event,
        "timestamp_utc": ts,
        "monotonic_ns": mono,
        "source": source,
        "confidence": 1.0,
        "provenance": provenance.to_dict(),
    }
    
    # Add optional fields
    if inputs is not None:
        payload["inputs"] = inputs
    if outputs is not None:
        payload["outputs"] = outputs
    if state_before is not None:
        payload["state_before"] = state_before
    if state_after is not None:
        payload["state_after"] = state_after
    if duration_ns is not None:
        payload["duration_ns"] = duration_ns
    if call_stack is not None:
        payload["call_stack"] = call_stack
    if trace_id is not None:
        payload["trace_id"] = trace_id
    if tags is not None:
        payload["tags"] = tags
    
    # Compute deterministic ID
    payload_bytes = canonicalize(payload)
    observation_id = compute_observation_id(payload_bytes, producer_id)
    
    # Create observation
    return Observation(
        observation_id=observation_id,
        schema_version="obs.v1",
        kind=kind,
        subject=subject,
        event=event,
        timestamp_utc=ts,
        monotonic_ns=mono,
        source=source,
        provenance=provenance,
        confidence=1.0,
        inputs=inputs,
        outputs=outputs,
        state_before=state_before,
        state_after=state_after,
        duration_ns=duration_ns,
        call_stack=call_stack,
        trace_id=trace_id,
        tags=tags,
    )


def validate_observation_schema(obs_dict: Dict[str, Any]) -> bool:
    """
    Validate observation against schema.
    
    Args:
        obs_dict: Observation dictionary
        
    Returns:
        True if valid
        
    Raises:
        ValueError: If validation fails
    """
    required_fields = [
        "observation_id", "schema_version", "kind", "subject",
        "event", "timestamp_utc", "monotonic_ns", "source", "provenance"
    ]
    
    for field in required_fields:
        if field not in obs_dict:
            raise ValueError(f"Missing required field: {field}")
    
    # Validate provenance
    prov = obs_dict["provenance"]
    prov_required = ["producer_id", "observer_version", "ingest_seq"]
    for field in prov_required:
        if field not in prov:
            raise ValueError(f"Missing provenance field: {field}")
    
    # Validate confidence
    confidence = obs_dict.get("confidence", 1.0)
    if not 0 <= confidence <= 1:
        raise ValueError(f"Confidence must be in [0,1], got {confidence}")
    
    return True
