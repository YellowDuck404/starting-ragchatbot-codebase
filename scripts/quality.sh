#!/bin/bash
# Run the full quality-check suite: formatting check + tests.
# Use this before committing or in CI.
# Usage: ./scripts/quality.sh
set -e

echo "=============================================="
echo " Quality checks"
echo "=============================================="

echo ""
echo "[1/2] Black formatting check"
uv run black --check backend/ main.py

echo ""
echo "[2/2] Test suite"
uv run pytest

echo ""
echo "=============================================="
echo " All quality checks passed."
echo "=============================================="
