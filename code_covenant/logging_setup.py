"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.logging_setup                    ║
# ║ purpose:      Single entry point for configuring Python's    ║
# ║               logging module across every Code Covenant CLI. ║
# ║               Exposes configure_logging(verbose, quiet) so   ║
# ║               argparse flags translate into the right level  ║
# ║               without every tool reinventing the wiring.     ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - verbose: bool (DEBUG when True)                          ║
# ║   - quiet: bool (WARNING when True; overrides verbose)       ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - None (side effect: logging is configured)                ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must be idempotent — calling twice must not duplicate    ║
# ║     handlers                                                 ║
# ║   - Must write to stderr, never stdout                       ║
# ║   - Must never mutate the root logger's existing handlers    ║
# ║     beyond attaching its own                                 ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - After configure_logging, logging.getLogger(...) respects ║
# ║     the requested level                                      ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Attaches a StreamHandler to the root logger              ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not route logs to stdout                              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one obvious configuration helper               ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       logging                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import logging
import sys

_HANDLER_ATTR = "_code_covenant_handler"


def configure_logging(*, verbose: bool = False, quiet: bool = False) -> int:
    """Configure the root logger. Returns the effective numeric level."""
    level = _resolve_level(verbose=verbose, quiet=quiet)
    root = logging.getLogger()
    root.setLevel(level)
    if not getattr(root, _HANDLER_ATTR, False):
        handler = logging.StreamHandler(stream=sys.stderr)
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        root.addHandler(handler)
        setattr(root, _HANDLER_ATTR, True)
    return level


def _resolve_level(*, verbose: bool, quiet: bool) -> int:
    if quiet:
        return logging.WARNING
    if verbose:
        return logging.DEBUG
    return logging.INFO
