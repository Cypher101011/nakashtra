# Observer Package - Architectural Contract

## Purpose

The observer package provides **omniscient but powerless** perception of system behavior.

## Core Principle

**OBSERVERS RECORD ONLY. THEY NEVER INFER.**

## What Observer Does

✅ **Records facts about what happened**:
- Function calls and returns
- Exceptions and errors
- State changes
- Resource usage
- Timing and duration
- Call stacks

✅ **Ensures data quality**:
- Sanitizes PII and secrets
- Canonicalizes for deduplication
- Persists durably via WAL
- Enforces schema compliance

✅ **Provides observability**:
- Complete system perception
- Immutable ground truth
- Replay capability
- Audit trail

## What Observer Does NOT Do

❌ **No inference**: Does not classify, correlate, or interpret
❌ **No reasoning**: Does not apply rules or derive conclusions
❌ **No decision making**: Does not filter by importance or relevance
❌ **No cognition**: Does not plan, strategize, or choose
❌ **No side effects**: Read-only perception, writes only observations

## Import Boundaries (ENFORCED)

Observer modules **MUST NOT** import:
- `nakshatra.reasoning.*` - Reasoning lives in separate package
- `nakshatra.cognitive.*` - Cognition lives in separate package
- `nakshatra.cognition.*` - Planning/strategy not in observer

These boundaries are enforced by CI checks.

## Data Flow

```
Runtime Events
      ↓
  @observe decorator
      ↓
  Watcher (orchestration)
      ↓
  Sanitizer (PII removal)
      ↓
  Canonicalization (dedup)
      ↓
  WAL (durability)
      ↓
  COMMITTED MEMORY (immutable ground truth)
```

## Key Concepts

### Observation
An immutable record of a single event. Contains:
- What happened (kind, subject, event)
- When it happened (timestamp, monotonic_ns)
- Context (inputs, outputs, state)
- Provenance (who observed, version)

### Watcher
The central orchestrator that:
- Registers hooks
- Captures observations
- Routes to WAL and memory
- Does NOT interpret or filter

### Hook
A mechanism to capture events (decorators, instrumentation).
Hooks are lightweight and non-invasive.

## Testing

Observer tests must verify:
- Observations are deterministic (same input → same ID)
- No inference occurs (pure data capture)
- Sanitization works (PII redacted)
- WAL durability (no loss on crash)
- Import boundaries respected (no reasoning imports)

## Design Philosophy

> "The observer is a camera, not a detective."

It sees everything but understands nothing. Understanding comes later, in the reasoning layer.

## Version

Observer v1.0 - Architectural contract established 2026-02-06
