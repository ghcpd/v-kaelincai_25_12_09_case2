#!/bin/bash
# Test runner for Claude-haiku-4.5 greenfield project
# Runs all integration tests and generates reports

set -e

echo "=== Claude-haiku-4.5 Test Suite ==="
echo ""

# Check environment
if [ -z "$VIRTUAL_ENV" ]; then
    echo "⚠️  Virtual environment not activated"
    echo "   Run: source .venv/bin/activate"
    exit 1
fi

# Create results directory
mkdir -p results logs

# Run tests with coverage
echo "Running integration tests..."
echo ""

python -m pytest tests/ \
    -v \
    --tb=short \
    --cov=src/logistics_v2 \
    --cov-report=html:results/coverage_html \
    --cov-report=json:results/coverage.json \
    --cov-report=term-missing \
    -x \
    2>&1 | tee logs/test_output.log

echo ""
echo "✓ Tests complete!"
echo ""
echo "📊 Results:"
echo "  - Test output: logs/test_output.log"
echo "  - Coverage:    results/coverage_html/index.html"
echo "  - Metrics:     results/coverage.json"
echo ""

# Summary
echo "=== Test Summary ==="
grep -E "passed|failed|error" logs/test_output.log | tail -5 || echo "See logs/test_output.log for details"
echo ""
