#!/bin/bash
# Auto-format all Python code in the project with Black.
# Usage: ./scripts/format.sh
set -e

echo "==> Formatting Python code with Black..."
uv run black backend/ main.py
echo "==> Done. Code formatted."
