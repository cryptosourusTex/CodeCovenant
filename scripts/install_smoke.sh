#!/usr/bin/env bash
# Installation smoke test.
# Creates an ephemeral venv, installs the project editable, runs every
# registered CLI entry point with --help, and reports.
# Keeps the project's normal environment untouched.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VENV="$(mktemp -d)/smoke-venv"
PY="${PYTHON:-python3}"

echo "==> creating venv at $VENV"
"$PY" -m venv "$VENV"
# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "==> upgrading pip"
pip install --upgrade pip > /dev/null

echo "==> installing project (editable)"
pip install -e "$ROOT" > /tmp/cc_install.log 2>&1 || {
    echo "pip install failed; last 20 lines of log:"
    tail -20 /tmp/cc_install.log
    exit 1
}

echo "==> running --help on every entry point"
ENTRY_POINTS=(
    code-covenant
    code-covenant-validate-cpc
    code-covenant-contractize
    code-covenant-inventory
    code-covenant-report
    code-covenant-propose
    code-covenant-iterate
    code-covenant-portfolio
    code-covenant-decanter
    code-covenant-piranha
    code-covenant-analytics
    code-covenant-refine
    code-covenant-overnight
)
for ep in "${ENTRY_POINTS[@]}"; do
    if ! "$ep" --help > /dev/null 2>&1; then
        echo "FAIL: $ep --help exited non-zero"
        exit 1
    fi
    echo "ok   $ep"
done

echo "==> verifying code-covenant --version"
code-covenant --version

echo "==> cleaning up venv"
deactivate
rm -rf "$(dirname "$VENV")"

echo "==> install smoke test passed"
