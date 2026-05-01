"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.cli                              ║
# ║ purpose:      Main command-line dispatcher. Routes           ║
# ║               subcommands (validate-cpc today; contractize,  ║
# ║               propose, run in later stages) to their tool    ║
# ║               entry points.                                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - argv: list[str] | None                                   ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - int exit code                                            ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not expose subcommands that are not yet implemented ║
# ║   - Must surface --help for every registered subcommand      ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Exit code matches the subcommand's exit code             ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes to stdout/stderr                                  ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add subcommands for stages not yet implemented    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] thin dispatch layer, no logic                  ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       cli                                            ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import sys

from code_covenant import __version__
from code_covenant.logging_setup import configure_logging
from code_covenant.tools import analytics as analytics_tool
from code_covenant.tools import contractize as contractize_tool
from code_covenant.tools import decanter as decanter_tool
from code_covenant.tools import inventory as inventory_tool
from code_covenant.tools import piranha as piranha_tool
from code_covenant.tools import iterate as iterate_tool
from code_covenant.tools import overnight as overnight_tool
from code_covenant.tools import portfolio as portfolio_tool
from code_covenant.tools import propose as propose_tool
from code_covenant.tools import refine as refine_tool
from code_covenant.tools import report as report_tool
from code_covenant.tools import validate_cpc_format


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="code-covenant",
        description="Code Covenant: governance layer for agentic coding.",
    )
    parser.add_argument("--version", action="version", version=f"code-covenant {__version__}")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable DEBUG-level logging to stderr.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress INFO logs; only WARNING and above reach stderr.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser(
        "validate-cpc",
        help="Validate CPC headers across a file or directory.",
        add_help=False,
    )
    sub.add_parser(
        "contractize",
        help="Emit draft CPCs for a Python project.",
        add_help=False,
    )
    sub.add_parser(
        "inventory",
        help="List file-level CPCs discovered under a source tree.",
        add_help=False,
    )
    sub.add_parser(
        "report",
        help="Write an aggregate report for a source tree.",
        add_help=False,
    )
    sub.add_parser(
        "propose",
        help="Evaluate or roll back a proposal against the gate.",
        add_help=False,
    )
    sub.add_parser(
        "iterate",
        help="Run repeated proposal attempts against one target file.",
        add_help=False,
    )
    sub.add_parser(
        "portfolio",
        help="Run a timeboxed portfolio pass over a contractized project.",
        add_help=False,
    )
    sub.add_parser(
        "decanter",
        help="Scan a project for agent-hook candidates and classify hook levels 0-6.",
        add_help=False,
    )
    sub.add_parser(
        "piranha",
        help="Aggressive sandbox-only lab. Requires explicit confirmation.",
        add_help=False,
    )
    sub.add_parser(
        "analytics",
        help="Emit Phase 11 analytics artifacts from a ledger.jsonl.",
        add_help=False,
    )
    sub.add_parser(
        "refine",
        help="Ask an LLM to refine the CPC of a single source file.",
        add_help=False,
    )
    sub.add_parser(
        "overnight",
        help="End-to-end overnight orchestrator (sandbox + analyse + ratchet).",
        add_help=False,
    )

    args, rest = parser.parse_known_args(argv)

    configure_logging(verbose=args.verbose, quiet=args.quiet)

    if args.command == "validate-cpc":
        return validate_cpc_format.main(rest)
    if args.command == "contractize":
        return contractize_tool.main(rest)
    if args.command == "inventory":
        return inventory_tool.main(rest)
    if args.command == "report":
        return report_tool.main(rest)
    if args.command == "propose":
        return propose_tool.main(rest)
    if args.command == "iterate":
        return iterate_tool.main(rest)
    if args.command == "portfolio":
        return portfolio_tool.main(rest)
    if args.command == "decanter":
        return decanter_tool.main(rest)
    if args.command == "piranha":
        return piranha_tool.main(rest)
    if args.command == "analytics":
        return analytics_tool.main(rest)
    if args.command == "refine":
        return refine_tool.main(rest)
    if args.command == "overnight":
        return overnight_tool.main(rest)

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
