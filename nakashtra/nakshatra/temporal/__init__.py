"""
Temporal Authority Module
========================
Provides monotonic, hash-chained time authority.
- TemporalLedger: append-only, tamper-detectable history
- RunID allocation: never reused, monotonically increasing
- Hash-chain integrity: every entry cryptographically linked
"""

from nakshatra.temporal.ledger import TemporalLedger, LedgerEntry

__all__ = ['TemporalLedger', 'LedgerEntry']
