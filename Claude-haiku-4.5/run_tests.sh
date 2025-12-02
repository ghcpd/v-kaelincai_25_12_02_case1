#!/bin/bash
# run_tests.sh - Execute integration test suite

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"

echo "=========================================="
echo "Running Integration Tests"
echo "=========================================="
echo ""

# Activate virtual environment
if [ -d "$PROJECT_ROOT/.venv" ]; then
    source "$PROJECT_ROOT/.venv/bin/activate"
else
    echo "Virtual environment not found. Running setup.sh..."
    bash "$PROJECT_ROOT/setup.sh"
    source "$PROJECT_ROOT/.venv/bin/activate"
fi

# Create results directory
mkdir -p "$PROJECT_ROOT/results"
mkdir -p "$PROJECT_ROOT/logs"

# Run tests
TEST_FILE="$PROJECT_ROOT/tests/test_integration_v2.py"
RESULTS_FILE="$PROJECT_ROOT/results/test_results.json"
LOG_FILE="$PROJECT_ROOT/logs/test_log_post.txt"

echo "Test file: $TEST_FILE"
echo "Output: $RESULTS_FILE"
echo ""

if [ ! -f "$TEST_FILE" ]; then
    echo "Error: Test file not found at $TEST_FILE"
    exit 1
fi

# Run pytest with JSON report
python -m pytest "$TEST_FILE" \
    -v \
    --tb=short \
    --color=yes \
    --capture=no \
    2>&1 | tee "$LOG_FILE"

# Extract test summary
TEST_COUNT=$(grep -c "PASSED\|FAILED" "$LOG_FILE" || echo "0")
PASSED_COUNT=$(grep -c "PASSED" "$LOG_FILE" || echo "0")
FAILED_COUNT=$(grep -c "FAILED" "$LOG_FILE" || echo "0")

echo ""
echo "=========================================="
echo "Test Summary"
echo "=========================================="
echo "Total Tests: $TEST_COUNT"
echo "Passed: $PASSED_COUNT"
echo "Failed: $FAILED_COUNT"
echo "Log: $LOG_FILE"
echo ""

# Save JSON results
cat > "$RESULTS_FILE" << EOF
{
  "timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "total_tests": $TEST_COUNT,
  "passed": $PASSED_COUNT,
  "failed": $FAILED_COUNT,
  "log_file": "$LOG_FILE"
}
EOF

echo "Results saved to: $RESULTS_FILE"
echo ""
