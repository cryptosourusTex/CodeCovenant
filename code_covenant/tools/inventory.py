"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.inventory                  ║
# ║ purpose:      CLI that scans a source tree for file-level    ║
# ║               CPCs and prints them as a table, as JSON, or   ║
# ║               as a single-CPC dump via --show. Supports      ║
# ║               filtering by module glob, cohort, and risk     ║
# ║               bounds.                                        ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source directory                                         ║
# ║   - optional filters and output flags                        ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Table, JSON, or single CPC dump on stdout                ║
# ║   - Exit 0 on match, 1 if the filter yields zero, 2 on I/O   ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never modify source files                           ║
# ║   - Filter miss is a different exit code from I/O failure    ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - --json and --show produce machine-readable output        ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files; writes to stdout/stderr              ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not hide filter mismatches behind exit 0              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable table output                          ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       tools                                          ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from code_covenant.portfolio.scope import ScopeFilter, apply_scope
from code_covenant.reporting import (
    format_inventory_table,
    scan_source,
    target_to_dict,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-inventory",
        description=(
            "List the file-level CPCs discovered under a source tree. "
            "Supports filtering by module glob, cohort, and risk bounds."
        ),
    )
    parser.add_argument("source", help="Directory to scan.")
    parser.add_argument(
        "--module",
        action="append",
        default=[],
        help="Module glob(s) to include. Repeatable.",
    )
    parser.add_argument(
        "--cohort",
        action="append",
        default=[],
        help="Cohort filter. Repeatable.",
    )
    parser.add_argument("--min-risk", default=None, help="Minimum risk level.")
    parser.add_argument("--max-risk", default=None, help="Maximum risk level.")
    parser.add_argument(
        "--authority",
        action="append",
        default=[],
        help="Authority filter. Repeatable.",
    )
    parser.add_argument(
        "--show",
        default=None,
        help="Print the full CPC for this module path as JSON, then exit.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the matched targets as JSON instead of a table.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = Path(args.source).resolve()
    if not source.exists() or not source.is_dir():
        print(f"source directory not found: {source}", file=sys.stderr)
        return 2
    scan = scan_source(source)

    if args.show:
        match = next((t for t in scan.targets if t.module == args.show), None)
        if match is None:
            print(f"module not found: {args.show!r}", file=sys.stderr)
            return 1
        print(json.dumps(match.cpc, indent=2, sort_keys=True))
        return 0

    scope = ScopeFilter(
        modules=list(args.module),
        cohorts=list(args.cohort),
        authorities=list(args.authority),
        min_risk=args.min_risk,
        max_risk=args.max_risk,
    )
    targets = apply_scope(scan.targets, scope)

    if args.json:
        payload = {
            "scanned": scan.scanned,
            "targets": [target_to_dict(t) for t in targets],
            "missing_cpc": [str(p) for p in scan.missing_cpc],
            "parse_errors": [
                {"path": str(p), "reason": reason} for p, reason in scan.parse_errors
            ],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        sys.stdout.write(format_inventory_table(targets))

    return 0 if targets else 1


if __name__ == "__main__":
    sys.exit(main())
