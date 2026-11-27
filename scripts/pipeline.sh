#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== Running AyurSutra Verification Pipeline ==="

PYTHON="python3"
if [ -f "$ROOT_DIR/.venv/bin/python" ]; then
    PYTHON="$ROOT_DIR/.venv/bin/python"
fi

echo "[1/6] Python Linting (Ruff)..."
"$PYTHON" -m ruff check backend ai_service

echo "[2/6] Python Formatting (Ruff)..."
"$PYTHON" -m ruff format --check backend ai_service

echo "[3/6] Python Type Checking (MyPy)..."
"$PYTHON" -m mypy --explicit-package-bases backend ai_service

echo "[4/6] Python Unit Tests (Pytest)..."
"$PYTHON" -m pytest

echo "[5/6] Frontend Lint & Type-Check..."
(cd "$ROOT_DIR/frontend" && npm run lint && npm run type-check)

echo "[6/6] Frontend Unit Tests (Vitest)..."
(cd "$ROOT_DIR/frontend" && npm run test)

echo "=== ALL PIPELINE CHECKS PASSED ==="
