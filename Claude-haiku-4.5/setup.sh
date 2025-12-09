#!/bin/bash
# Setup script for Claude-haiku-4.5 greenfield project
# Run this once to set up the Python environment

set -e

echo "=== Claude-haiku-4.5 Greenfield Logistics Setup ==="
echo ""

# Create virtual environment
echo "1. Creating virtual environment..."
if [ -d ".venv" ]; then
    echo "   .venv already exists; skipping"
else
    python3 -m venv .venv
    echo "   ✓ Virtual environment created"
fi

# Activate virtual environment
echo "2. Activating virtual environment..."
source .venv/bin/activate
echo "   ✓ Virtual environment activated"

# Install dependencies
echo "3. Installing dependencies..."
pip install --upgrade pip setuptools wheel -q
pip install -r requirements.txt -q
echo "   ✓ Dependencies installed"

# Verify structure
echo "4. Verifying project structure..."
required_dirs=("src/logistics_v2" "tests" "data")
for dir in "${required_dirs[@]}"; do
    if [ -d "$dir" ]; then
        echo "   ✓ $dir exists"
    else
        echo "   ✗ $dir missing!"
        exit 1
    fi
done

# Check critical files
critical_files=(
    "src/logistics_v2/__init__.py"
    "src/logistics_v2/handler.py"
    "tests/conftest.py"
    "data/negative_weight_graph.json"
)
for file in "${critical_files[@]}"; do
    if [ -f "$file" ]; then
        echo "   ✓ $file exists"
    else
        echo "   ✗ $file missing!"
        exit 1
    fi
done

echo ""
echo "✓ Setup complete!"
echo ""
echo "Next steps:"
echo "  1. Activate environment:  source .venv/bin/activate"
echo "  2. Run tests:             pytest tests/ -v"
echo "  3. Run with coverage:     pytest tests/ --cov=src --cov-report=html"
echo ""
