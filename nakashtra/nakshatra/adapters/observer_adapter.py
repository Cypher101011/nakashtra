"""
Observer → Memory Adapter
==========================

Adapts observations to memory store format and writes to committed memory.

CRITICAL: Observations go ONLY to committed memory (immutable ground truth).
Never to staged memory (that's for reasoning outputs).
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime, timezone

from nakshatra.observer.observation import Observation, validate_observation_schema

logger = logging.getLogger(__name__)


class ObservationWriter:
    """
    Writes observations to committed memory.
    
    Responsibilities:
    - Validate observation schema
    - Transform to memory record format
    - Write to committed memory only
    - Deduplicate by observation_id
    - Track write metrics
    
    NOT responsible for:
    - Inference or reasoning
    - Staged memory writes
    - Filtering or classification
    """
    
    def __init__(self, memory_store: Optional['MemoryStore'] = None):
        self.memory_store = memory_store
        
        # Stats
        self._stats = {
            "writes_attempted": 0,
            "writes_succeeded": 0,
            "writes_duplicated": 0,
            "writes_failed": 0,
        }
        
        logger.info("ObservationWriter initialized")
    
    def to_memory_record(self, observation: Observation) -> Dict[str, Any]:
        """
        Convert observation to memory record format.
        
        Args:
            observation: Observation to convert
            
        Returns:
            Memory record dict
        """
        # Use observation dict as-is (it's already well-structured)
        record = observation.to_dict()
        
        # Add memory-specific fields
        record["_memory_type"] = "observation"
        record["_committed"] = True
        record["_committed_at"] = datetime.now(timezone.utc).isoformat()
        
        return record
    
    def write_committed(self, observation: Observation) -> bool:
        """
        Write observation to committed memory.
        
        Args:
            observation: Observation to write
            
        Returns:
            True if written, False if duplicate or failed
        """
        self._stats["writes_attempted"] += 1
        
        try:
            # Validate schema
            obs_dict = observation.to_dict()
            validate_observation_schema(obs_dict)
            
            # Convert to memory record
            record = self.to_memory_record(observation)
            
            # Write to committed memory
            if self.memory_store:
                # Check if already exists (deduplication)
                existing = self.memory_store.get_by_id(observation.observation_id)
                if existing:
                    logger.debug(
                        f"Observation already committed: {observation.observation_id}"
                    )
                    self._stats["writes_duplicated"] += 1
                    return False
                
                # Write to committed
                self.memory_store.write_committed(
                    key=observation.observation_id,
                    value=record,
                )
                
                self._stats["writes_succeeded"] += 1
                logger.debug(
                    f"Observation committed: {observation.observation_id}"
                )
                return True
            else:
                # No memory store - just log
                logger.warning("No memory store configured")
                return False
                
        except Exception as e:
            self._stats["writes_failed"] += 1
            logger.error(
                f"Failed to write observation {observation.observation_id}: {e}"
            )
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """Get writer statistics."""
        return self._stats.copy()


class ObservationQuery:
    """
    Queries committed observations from memory.
    
    Used by reasoning layer to read observations.
    """
    
    def __init__(self, memory_store: Optional['MemoryStore'] = None):
        self.memory_store = memory_store
    
    def query_by_time_window(
        self,
        start_time: datetime,
        end_time: datetime,
        kind: Optional[str] = None,
        subject: Optional[str] = None,
    ) -> list[Observation]:
        """
        Query observations by time window.
        
        Args:
            start_time: Start of window
            end_time: End of window
            kind: Optional filter by observation kind
            subject: Optional filter by subject
            
        Returns:
            List of observations
        """
        if not self.memory_store:
            return []
        
        # Query committed memory
        # (Implementation depends on memory store API)
        # This is a placeholder for the query interface
        
        results = []
        # TODO: Implement actual query when memory store API is defined
        
        return results
    
    def query_by_subject(
        self,
        subject: str,
        limit: int = 100,
    ) -> list[Observation]:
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
        
        # TODO: Implement when memory store API is defined
        return []
    
    def get_by_id(self, observation_id: str) -> Optional[Observation]:
        """
        Get observation by ID.
        
        Args:
            observation_id: Observation ID
            
        Returns:
            Observation if found
        """
        if not self.memory_store:
            return None
        
        record = self.memory_store.get_by_id(observation_id)
        if record and record.get("_memory_type") == "observation":
            return Observation.from_dict(record)
        
        return None
