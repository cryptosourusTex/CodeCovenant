#!/usr/bin/env bash
# Code Covenant completion gate.
# Runs CPC format validation, the pytest suite, and bytecode compilation.
# All three must pass before any work is reported complete.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY="${PYTHON:-python3}"

echo "==> validate_cpc_format"
"$PY" -m code_covenant.tools.validate_cpc_format .

echo "==> pytest"
"$PY" -m pytest -q

echo "==> compileall"
"$PY" -m compileall -q code_covenant

if "$PY" -c "import mypy" >/dev/null 2>&1; then
    echo "==> mypy"
    "$PY" -m mypy code_covenant
else
    echo "==> mypy (skipped — install with: pip install -e .[dev])"
fi

echo "==> all checks passed"
