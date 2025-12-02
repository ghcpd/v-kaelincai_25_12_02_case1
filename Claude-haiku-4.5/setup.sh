#!/bin/bash
# setup.sh - One-command setup for v2 routing service

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"

echo "=========================================="
echo "Logistics Routing Service v2 - Setup"
echo "=========================================="
echo ""

# Step 1: Create virtual environment
echo "[1/4] Creating Python virtual environment..."
if [ ! -d "$PROJECT_ROOT/.venv" ]; then
    python3 -m venv "$PROJECT_ROOT/.venv"
    echo "  ✓ Virtual environment created"
else
    echo "  ✓ Virtual environment already exists"
fi

# Step 2: Activate and upgrade pip
echo "[2/4] Installing dependencies..."
source "$PROJECT_ROOT/.venv/bin/activate"
pip install --upgrade pip setuptools wheel > /dev/null 2>&1
pip install pytest requests > /dev/null 2>&1
echo "  ✓ Dependencies installed"

# Step 3: Verify structure
echo "[3/4] Verifying project structure..."
required_dirs=(
    "$PROJECT_ROOT/src/v2"
    "$PROJECT_ROOT/tests"
    "$PROJECT_ROOT/data"
    "$PROJECT_ROOT/mocks"
    "$PROJECT_ROOT/results"
    "$PROJECT_ROOT/logs"
)

for dir in "${required_dirs[@]}"; do
    mkdir -p "$dir"
done
echo "  ✓ Directory structure verified"

# Step 4: Run health check
echo "[4/4] Running health check..."
python3 "$PROJECT_ROOT/src/v2/routing_service.py" > /dev/null 2>&1 && echo "  ✓ Service loads successfully" || echo "  ✗ Service load failed"

echo ""
echo "=========================================="
echo "Setup Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Start mock API server:"
echo "     ./run_mock_server.sh"
echo ""
echo "  2. Run integration tests:"
echo "     ./run_tests.sh"
echo ""
echo "  3. Run full test suite:"
echo "     ./run_all.sh"
echo ""
