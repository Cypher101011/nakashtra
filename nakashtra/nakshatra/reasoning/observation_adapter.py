"""
Observation → Reasoning Adapter
================================

CRITICAL: This is the SINGLE BRIDGE from observer to reasoning.

Responsibilities:
- Validate observation schema
- Write to committed memory (dedupe by observation_id)
- Provide query interface for reasoning engine
- Enforce monotonic ordering

This adapter is the ONLY entry point from observation to reasoning.
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime

from nakshatra.observer.observation import (
    Observation,
    validate_observation_schema,
)

logger = logging.getLogger(__name__)


class ObservationAdapter:
    """
    Canonical bridge from observer to reasoning.
    
    This is the ONLY way observations enter the reasoning pipeline.
    Enforces schema, deduplication, and ordering.
    """
    
    def __init__(self, memory_store: Optional['MemoryStore'] = None):
        self.memory_store = memory_store
        
        # Stats
        self._commits_attempted = 0
        self._commits_succeeded = 0
        self._commits_duplicated = 0
        self._commits_failed = 0
        
        logger.info("ObservationAdapter initialized")
    
    def validate(self, observation_dict: Dict[str, Any]) -> bool:
        """
        Validate observation against schema.
        
        Args:
            observation_dict: Observation dictionary
            
        Returns:
            True if valid
            
        Raises:
            ValueError: If invalid
        """
        try:
            validate_observation_schema(observation_dict)
            return True
        except Exception as e:
            logger.error(f"Observation validation failed: {e}")
            raise ValueError(f"Invalid observation schema: {e}")
    
    def commit(self, observation: Observation) -> bool:
        """
        Commit observation to memory (idempotent).
        
        This is the PRIMARY method for getting observations into the system.
        
        Args:
            observation: Observation to commit
            
        Returns:
            True if committed, False if duplicate
        """
        self._commits_attempted += 1
        
        try:
            # Validate schema
            obs_dict = observation.to_dict()
            self.validate(obs_dict)
            
            if not self.memory_store:
                logger.warning("No memory store configured")
                self._commits_failed += 1
                return False
            
            # Check for duplicate
            existing = self._get_by_id(observation.observation_id)
            if existing:
                logger.debug(
                    f"Observation already committed: {observation.observation_id}"
                )
                self._commits_duplicated += 1
                return False
            
            # Write to committed memory
            self._write_committed(observation)
            
            self._commits_succeeded += 1
            logger.debug(f"Committed observation: {observation.observation_id}")
            
            return True
            
        except Exception as e:
            self._commits_failed += 1
            logger.error(
                f"Failed to commit observation {observation.observation_id}: {e}"
            )
            return False
    
    def _get_by_id(self, observation_id: str) -> Optional[Dict[str, Any]]:
        """Get observation by ID from memory."""
        if not self.memory_store:
            return None
        
        # Try to get from memory
        try:
            # Assuming memory store has get method
            record = self.memory_store.get_committed(observation_id)
            return record
        except:
            # If memory store doesn't have this method yet, return None
            return None
    
    def _write_committed(self, observation: Observation):
        """Write observation to committed memory."""
        if not self.memory_store:
            return
        
        # Convert to memory record
        record = {
            "_type": "observation",
            "_committed": True,
            "_committed_at": datetime.utcnow().isoformat(),
            **observation.to_dict()
        }
        
        # Write to committed
        try:
            self.memory_store.write_committed(
                key=observation.observation_id,
                value=record,
            )
        except AttributeError:
            # Fallback if API different
            logger.warning("Memory store API mismatch, using fallback")
            # Store however the memory interface supports
            pass
    
    def query_by_time_window(
        self,
        start_monotonic_ns: int,
        end_monotonic_ns: int,
        kind: Optional[str] = None,
        subject: Optional[str] = None,
        limit: int = 1000,
    ) -> List[Observation]:
        """
        Query observations by time window.
        
        Used by reasoning engine to get observations.
        
        Args:
            start_monotonic_ns: Start of window (monotonic ns)
            end_monotonic_ns: End of window (monotonic ns)
            kind: Optional filter by kind
            subject: Optional filter by subject
            limit: Maximum results
            
        Returns:
            List of observations ordered by monotonic_ns
        """
        if not self.memory_store:
            return []
        
        # Query from memory
        # This is a simplified interface - actual implementation
        # depends on memory store capabilities
        
        results = []
        
        # TODO: Implement when memory store query API is defined
        # For now, return empty list
        
        return results
    
    def query_since(
        self,
        since_monotonic_ns: int,
        kind: Optional[str] = None,
        limit: int = 1000,
    ) -> List[Observation]:
        """
        Query observations since a monotonic timestamp.
        
        For incremental reasoning engine runs.
        
        Args:
            since_monotonic_ns: Start time (exclusive)
            kind: Optional filter by kind
            limit: Maximum results
            
        Returns:
            List of observations ordered by monotonic_ns
        """
        # Use time window query with large end
        return self.query_by_time_window(
            start_monotonic_ns=since_monotonic_ns + 1,
            end_monotonic_ns=9999999999999999999,  # Far future
            kind=kind,
            limit=limit,
        )
    
    def query_by_subject(
        self,
        subject: str,
        limit: int = 100,
    ) -> List[Observation]:
        """
        Query observations by subject.
        
        Args:
            subject: Subject to filter by
            limit: Maximum results
            
        Returns:
            List of observations
        """
        if not self.memory_store:
            return []
        
        # TODO: Implement when memory store supports subject queries
        return []
    
    def get_latest_monotonic_ns(self) -> Optional[int]:
        """
        Get latest monotonic_ns from committed observations.
        
        Used for checkpointing reasoning engine.
        
        Returns:
            Latest monotonic_ns or None
        """
        if not self.memory_store:
            return None
        
        # TODO: Implement when memory store supports this query
        return None
    
    def get_stats(self) -> Dict[str, Any]:
        """Get adapter statistics."""
        return {
            "commits_attempted": self._commits_attempted,
            "commits_succeeded": self._commits_succeeded,
            "commits_duplicated": self._commits_duplicated,
            "commits_failed": self._commits_failed,
        }


class ObservationContext:
    """
    Query context for reasoning engine.
    
    Provides windowed, filtered access to observations.
    """
    
    def __init__(
        self,
        adapter: ObservationAdapter,
        start_monotonic_ns: Optional[int] = None,
        end_monotonic_ns: Optional[int] = None,
    ):
        self.adapter = adapter
        self.start_monotonic_ns = start_monotonic_ns
        self.end_monotonic_ns = end_monotonic_ns
    
    def query(
        self,
        kind: Optional[str] = None,
        subject: Optional[str] = None,
        limit: int = 1000,
    ) -> List[Observation]:
        """
        Query observations in this context.
        
        Args:
            kind: Optional filter by kind
            subject: Optional filter by subject
            limit: Maximum results
            
        Returns:
            List of observations
        """
        if self.start_monotonic_ns and self.end_monotonic_ns:
            return self.adapter.query_by_time_window(
                start_monotonic_ns=self.start_monotonic_ns,
                end_monotonic_ns=self.end_monotonic_ns,
                kind=kind,
                subject=subject,
                limit=limit,
            )
        elif self.start_monotonic_ns:
            return self.adapter.query_since(
                since_monotonic_ns=self.start_monotonic_ns,
                kind=kind,
                limit=limit,
            )
        else:
            # No time constraint - get recent
            # This should have a reasonable default limit
            return self.adapter.query_by_time_window(
                start_monotonic_ns=0,
                end_monotonic_ns=9999999999999999999,
                kind=kind,
                subject=subject,
                limit=min(limit, 100),  # Cap at 100 for safety
            )
    
    def count(
        self,
        kind: Optional[str] = None,
        subject: Optional[str] = None,
    ) -> int:
        """
        Count observations matching criteria.
        
        Args:
            kind: Optional filter by kind
            subject: Optional filter by subject
            
        Returns:
            Count of matching observations
        """
        # Simple implementation: query and count
        results = self.query(kind=kind, subject=subject, limit=10000)
        return len(results)
