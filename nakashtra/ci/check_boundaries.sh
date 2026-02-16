#!/bin/bash
# CI Boundary Enforcement
# Ensures architectural boundaries are maintained

set -e

echo "==================================================================="
echo "Nakshatra Architectural Boundary Checks"
echo "==================================================================="
echo ""

EXIT_CODE=0

# Check 1: Observer must not import reasoning or cognition
echo "Check 1: Observer import boundaries..."
if grep -r "from nakshatra.reasoning" nakshatra/observer/ 2>/dev/null; then
    echo "❌ FAIL: Observer imports reasoning (forbidden)"
    echo "   Observer must record only, never infer"
    EXIT_CODE=1
elif grep -r "import nakshatra.reasoning" nakshatra/observer/ 2>/dev/null; then
    echo "❌ FAIL: Observer imports reasoning (forbidden)"
    EXIT_CODE=1
elif grep -r "from nakshatra.cognitive" nakshatra/observer/ 2>/dev/null; then
    echo "❌ FAIL: Observer imports cognitive (forbidden)"
    EXIT_CODE=1
elif grep -r "from nakshatra.cognition" nakshatra/observer/ 2>/dev/null; then
    echo "❌ FAIL: Observer imports cognition (forbidden)"
    EXIT_CODE=1
else
    echo "✅ PASS: Observer respects import boundaries"
fi
echo ""

# Check 2: Reasoning must not import cognition or LLM libs
echo "Check 2: Reasoning import boundaries..."
if grep -r "from nakshatra.cognitive" nakshatra/reasoning/ 2>/dev/null; then
    echo "❌ FAIL: Reasoning imports cognitive (forbidden)"
    echo "   Reasoning must be deterministic, no LLM"
    EXIT_CODE=1
elif grep -r "from nakshatra.cognition" nakshatra/reasoning/ 2>/dev/null; then
    echo "❌ FAIL: Reasoning imports cognition (forbidden)"
    EXIT_CODE=1
elif grep -r "import openai" nakshatra/reasoning/ 2>/dev/null; then
    echo "❌ FAIL: Reasoning imports openai (forbidden)"
    echo "   LLM reasoning belongs in cognition layer"
    EXIT_CODE=1
elif grep -r "import anthropic" nakshatra/reasoning/ 2>/dev/null; then
    echo "❌ FAIL: Reasoning imports anthropic (forbidden)"
    EXIT_CODE=1
else
    echo "✅ PASS: Reasoning respects import boundaries"
fi
echo ""

# Check 3: Observer must have README contract
echo "Check 3: Architectural documentation..."
if [ ! -f "nakshatra/observer/README.md" ]; then
    echo "❌ FAIL: Missing nakshatra/observer/README.md"
    echo "   Observer must document its contract"
    EXIT_CODE=1
elif [ ! -f "nakshatra/reasoning/README.md" ]; then
    echo "❌ FAIL: Missing nakshatra/reasoning/README.md"
    echo "   Reasoning must document its contract"
    EXIT_CODE=1
else
    echo "✅ PASS: Architectural contracts documented"
fi
echo ""

# Check 4: Observer files must not contain inference keywords
echo "Check 4: Observer code content validation..."
INFERENCE_KEYWORDS="infer|classify|predict|decide|plan|strategy"
if grep -r -E "$INFERENCE_KEYWORDS" nakshatra/observer/*.py 2>/dev/null | grep -v "# "; then
    echo "⚠️  WARNING: Observer code contains inference-like keywords"
    echo "   Review to ensure observer is not reasoning"
    # Don't fail, just warn
else
    echo "✅ PASS: Observer code appears inference-free"
fi
echo ""

# Summary
echo "==================================================================="
if [ $EXIT_CODE -eq 0 ]; then
    echo "✅ All boundary checks PASSED"
    echo "==================================================================="
else
    echo "❌ Boundary violations detected"
    echo "==================================================================="
    echo ""
    echo "Fix these issues before merging:"
    echo "1. Remove forbidden imports"
    echo "2. Move inference logic to reasoning/"
    echo "3. Move LLM logic to cognitive/ or cognition/"
    echo ""
fi

exit $EXIT_CODE
