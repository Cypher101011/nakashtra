"""
Write-Ahead Log (WAL)
=====================

Durable, append-only log for observations before they reach committed memory.
Ensures no observation loss even if memory store is unavailable.
"""

import os
import json
import logging
import threading
from typing import List, Optional, Iterator
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass

from nakshatra.observer.observation import Observation

logger = logging.getLogger(__name__)


@dataclass
class WALEntry:
    """Entry in the WAL."""
    sequence: int
    observation_id: str
    payload: bytes  # JSON-encoded observation
    timestamp: str
    
    def to_line(self) -> bytes:
        """Convert to WAL line format."""
        entry_dict = {
            "seq": self.sequence,
            "obs_id": self.observation_id,
            "ts": self.timestamp,
            "payload": self.payload.decode("utf-8"),
        }
        return json.dumps(entry_dict, separators=(",", ":")).encode("utf-8") + b"\n"
    
    @classmethod
    def from_line(cls, line: bytes) -> 'WALEntry':
        """Parse from WAL line."""
        entry_dict = json.loads(line.decode("utf-8"))
        return cls(
            sequence=entry_dict["seq"],
            observation_id=entry_dict["obs_id"],
            payload=entry_dict["payload"].encode("utf-8"),
            timestamp=entry_dict["ts"],
        )


class WriteAheadLog:
    """
    Append-only durable log for observations.
    
    Features:
    - Atomic appends
    - Crash recovery
    - Sequential replay
    - Rotation support
    
    Format: One JSON object per line (newline-delimited JSON)
    """
    
    def __init__(
        self,
        wal_dir: str = "./wal",
        max_size_bytes: int = 100 * 1024 * 1024,  # 100MB
        rotate_on_recovery: bool = True,
    ):
        self.wal_dir = Path(wal_dir)
        self.max_size_bytes = max_size_bytes
        self.rotate_on_recovery = rotate_on_recovery
        
        # Create WAL directory
        self.wal_dir.mkdir(parents=True, exist_ok=True)
        
        # Current WAL file
        self.current_wal = self.wal_dir / "observations.wal"
        self.archived_dir = self.wal_dir / "archived"
        self.archived_dir.mkdir(exist_ok=True)
        
        # State
        self._sequence = 0
        self._file_handle: Optional[object] = None
        self._lock = threading.Lock()
        
        # Open WAL
        self._open_wal()
        
        logger.info(
            f"WAL initialized: {self.current_wal}, "
            f"max_size={max_size_bytes/1024/1024:.1f}MB"
        )
    
    def _open_wal(self):
        """Open WAL file for appending."""
        # Determine starting sequence
        if self.current_wal.exists():
            # Count existing entries
            with open(self.current_wal, "rb") as f:
                self._sequence = sum(1 for _ in f)
            logger.info(f"WAL exists with {self._sequence} entries")
        else:
            self._sequence = 0
        
        # Open for appending
        self._file_handle = open(self.current_wal, "ab", buffering=0)  # Unbuffered
    
    def append(self, observation: Observation) -> int:
        """
        Append observation to WAL.
        
        Args:
            observation: Observation to append
            
        Returns:
            Sequence number
        """
        with self._lock:
            # Serialize observation
            payload = json.dumps(
                observation.to_dict(),
                separators=(",", ":"),
            ).encode("utf-8")
            
            # Create WAL entry
            entry = WALEntry(
                sequence=self._sequence,
                observation_id=observation.observation_id,
                payload=payload,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
            
            # Append to file
            line = entry.to_line()
            self._file_handle.write(line)
            self._file_handle.flush()  # Force to disk
            os.fsync(self._file_handle.fileno())  # Ensure durability
            
            seq = self._sequence
            self._sequence += 1
            
            # Check if rotation needed
            if self.current_wal.stat().st_size >= self.max_size_bytes:
                self._rotate()
            
            return seq
    
    def replay(self, from_sequence: int = 0) -> Iterator[Observation]:
        """
        Replay observations from WAL.
        
        Args:
            from_sequence: Starting sequence number
            
        Yields:
            Observations in order
        """
        with self._lock:
            # Close current file for reading
            if self._file_handle:
                self._file_handle.close()
                self._file_handle = None
        
        try:
            # Read from current WAL
            if self.current_wal.exists():
                with open(self.current_wal, "rb") as f:
                    for line in f:
                        if not line.strip():
                            continue
                        
                        entry = WALEntry.from_line(line)
                        
                        if entry.sequence < from_sequence:
                            continue
                        
                        # Deserialize observation
                        obs_dict = json.loads(entry.payload)
                        observation = Observation.from_dict(obs_dict)
                        
                        yield observation
        finally:
            # Reopen WAL for appending
            with self._lock:
                self._open_wal()
    
    def _rotate(self):
        """Rotate WAL file."""
        logger.info(f"Rotating WAL at {self._sequence} entries")
        
        # Close current file
        if self._file_handle:
            self._file_handle.close()
            self._file_handle = None
        
        # Move to archived
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        archived_name = f"observations_{timestamp}_{self._sequence}.wal"
        archived_path = self.archived_dir / archived_name
        
        self.current_wal.rename(archived_path)
        logger.info(f"Archived WAL: {archived_path}")
        
        # Reset sequence and reopen
        self._sequence = 0
        self._open_wal()
    
    def truncate(self, before_sequence: int):
        """
        Truncate WAL before given sequence.
        WARNING: This removes data - only use after successful commit to memory.
        
        Args:
            before_sequence: Remove entries before this sequence
        """
        with self._lock:
            # Close current file
            if self._file_handle:
                self._file_handle.close()
                self._file_handle = None
            
            # Read entries after truncation point
            kept_entries = []
            if self.current_wal.exists():
                with open(self.current_wal, "rb") as f:
                    for line in f:
                        if not line.strip():
                            continue
                        entry = WALEntry.from_line(line)
                        if entry.sequence >= before_sequence:
                            kept_entries.append(line)
            
            # Rewrite WAL with kept entries
            with open(self.current_wal, "wb") as f:
                for line in kept_entries:
                    f.write(line)
            
            logger.info(
                f"Truncated WAL: removed {before_sequence} entries, "
                f"kept {len(kept_entries)}"
            )
            
            # Reset sequence
            self._sequence = len(kept_entries)
            
            # Reopen
            self._open_wal()
    
    def get_stats(self) -> dict:
        """Get WAL statistics."""
        with self._lock:
            size = self.current_wal.stat().st_size if self.current_wal.exists() else 0
            
            # Count archived files
            archived_count = len(list(self.archived_dir.glob("*.wal")))
            
            return {
                "current_sequence": self._sequence,
                "current_size_bytes": size,
                "current_size_mb": size / (1024 * 1024),
                "archived_count": archived_count,
                "max_size_mb": self.max_size_bytes / (1024 * 1024),
            }
    
    def close(self):
        """Close WAL cleanly."""
        with self._lock:
            if self._file_handle:
                self._file_handle.close()
                self._file_handle = None
        logger.info("WAL closed")


class WALRecovery:
    """
    Handles WAL recovery on startup.
    
    Replays observations from WAL to memory store.
    """
    
    def __init__(self, wal: WriteAheadLog):
        self.wal = wal
    
    def recover(
        self,
        memory_writer: 'ObservationWriter',
        from_sequence: int = 0,
    ) -> int:
        """
        Recover observations from WAL.
        
        Args:
            memory_writer: Writer to commit observations
            from_sequence: Starting sequence
            
        Returns:
            Number of observations recovered
        """
        logger.info(f"Starting WAL recovery from sequence {from_sequence}")
        
        recovered = 0
        failed = 0
        
        for observation in self.wal.replay(from_sequence):
            try:
                # Attempt to commit to memory
                success = memory_writer.write_committed(observation)
                if success:
                    recovered += 1
                else:
                    # Likely duplicate - that's OK
                    logger.debug(
                        f"Skipped duplicate during recovery: "
                        f"{observation.observation_id}"
                    )
            except Exception as e:
                logger.error(
                    f"Failed to recover observation "
                    f"{observation.observation_id}: {e}"
                )
                failed += 1
        
        logger.info(
            f"WAL recovery complete: {recovered} recovered, "
            f"{failed} failed"
        )
        
        return recovered
