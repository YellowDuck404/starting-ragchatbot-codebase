#!/bin/bash
# Check formatting without modifying files. Exits non-zero if any file
# would be reformatted — suitable for CI / pre-commit gates.
# Usage: ./scripts/lint.sh
set -e

echo "==> Checking Python formatting with Black (no changes written)..."
uv run black --check --diff backend/ main.py
echo "==> Formatting check passed."
