"""Immutable stdlib-only behavior oracle for Piranha logging campaigns."""

from __future__ import annotations

import logging

from code_covenant.logging_setup import _resolve_level


def main() -> None:
    assert _resolve_level(verbose=False, quiet=False) == logging.INFO
    assert _resolve_level(verbose=True, quiet=False) == logging.DEBUG
    assert _resolve_level(verbose=False, quiet=True) == logging.WARNING
    assert _resolve_level(verbose=True, quiet=True) == logging.WARNING
    print("PIRANHA-LOGGING-ORACLE: PASS")


if __name__ == "__main__":
    main()
