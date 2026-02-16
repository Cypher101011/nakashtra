# Reasoning Package - Architectural Contract

## Purpose

The reasoning package provides **deterministic inference** from observed facts.

## Core Principle

**REASONING IS DETERMINISTIC. SAME OBSERVATIONS → SAME CONCLUSIONS.**

## What Reasoning Does

✅ **Applies logical rules**:
- Pattern matching on observations
- Condition evaluation
- Confidence calculation
- Causal chain construction

✅ **Produces derived statements**:
- Conclusions based on evidence
- Confidence scores
- Provenance to source observations
- Versioned rule applications

✅ **Maintains determinism**:
- No randomness
- No LLM calls
- No external state
- Reproducible outputs

## What Reasoning Does NOT Do

❌ **No LLM access**: Neural reasoning is Level-2+, not here
❌ **No planning**: Strategy lives in cognition layer
❌ **No goal generation**: Goals come from higher layers
❌ **No side effects**: Pure function from observations to conclusions
❌ **No direct commits**: Writes only to STAGED memory

## Import Boundaries (ENFORCED)

Reasoning modules **MUST NOT** import:
- `nakshatra.cognitive.*` - Cognition is higher level
- `nakshatra.cognition.*` - Planning/LLM not in reasoning
- Any LLM libraries (openai, anthropic, etc.)

Reasoning **MAY** import:
- `nakshatra.observer.*` - Reads observations (committed only)
- `nakshatra.memory.*` - Reads committed, writes staged

## Data Flow

```
COMMITTED MEMORY (observations)
      ↓
  Context Query (windowed, filtered)
      ↓
  Rule Evaluation (deterministic)
      ↓
  Derived Statement Creation
      ↓
  STAGED MEMORY (proposals, not law)
```

## Levels of Reasoning

### Level-1: Deterministic (THIS PACKAGE)
- Rule-based inference
- Pattern matching
- Confidence propagation
- No learning, no adaptation

### Level-2: Neuro-Symbolic (Future)
- LLM-augmented reasoning
- Semantic understanding
- Lives in cognition layer

### Level-3: Meta-Reasoning (Future)
- Reasoning about reasoning
- Hypothesis generation
- Lives in cognition layer

## Key Concepts

### Rule
A versioned, deterministic inference pattern:
```python
Rule(
    rule_id="login_bruteforce_v1",
    when=Condition(event="login_failed", count=3, window=600),
    then=Conclusion("suspect_bruteforce"),
    confidence=0.6,
)
```

### DerivedStatement
An inferred conclusion (NOT a fact):
```python
DerivedStatement(
    conclusion="suspect_bruteforce(user=alice)",
    based_on=[obs1_id, obs2_id, obs3_id],
    rule_id="login_bruteforce_v1",
    confidence=0.6,
    level=1,  # Level-1 reasoning
)
```

### Context
A query interface to committed observations:
```python
context = Context(
    window=TimeWindow(start, end),
    filter={"event": "login_failed"},
)
observations = context.query()
```

## Memory Interaction

**READ**: Committed memory only
- Observations are immutable facts
- Query by time, subject, kind
- Never modify committed memory

**WRITE**: Staged memory only
- Derived statements are proposals
- Not committed until promoted
- Can be discarded/modified

## Testing

Reasoning tests must verify:
- Determinism (same input → same output)
- Idempotency (re-run produces same results)
- No LLM calls (pure logic)
- Confidence math correctness
- Rule versioning works

## Design Philosophy

> "Reasoning is a pure function: Observations → Conclusions"

No surprises. No randomness. No magic.

If you need LLM reasoning, use the cognition layer.

## Version

Reasoning v1.0 - Architectural contract established 2026-02-06
