"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.report                     ║
# ║ purpose:      CLI that scans a source tree and writes a      ║
# ║               markdown summary report (cohort, risk,         ║
# ║               authority aggregates; files without CPC; parse ║
# ║               errors). Can emit JSON instead, and can write  ║
# ║               to a file or stdout.                           ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source directory                                         ║
# ║   - optional --output, --title, --json                       ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Markdown or JSON report on stdout or to a file           ║
# ║   - Exit 0 on success, 2 on bad input                        ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not modify source files                             ║
# ║   - Must write to --output exactly when requested            ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - JSON output is deterministic for identical input         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files                                       ║
# ║   - Writes to stdout or to the --output path                 ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not overwrite files outside --output                  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable markdown output                       ║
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

from code_covenant.reporting import (
    aggregate_inventory,
    format_aggregate_report,
    scan_source,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-report",
        description=(
            "Scan a source tree and produce an aggregate markdown report "
            "(or JSON via --json) summarising cohorts, risk, and authority."
        ),
    )
    parser.add_argument("source", help="Directory to scan.")
    parser.add_argument(
        "--output",
        default=None,
        help="Write the report to this file (default: stdout).",
    )
    parser.add_argument(
        "--title",
        default="Code Covenant Report",
        help="Override the report title.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the aggregates as JSON instead of markdown.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = Path(args.source).resolve()
    if not source.exists() or not source.is_dir():
        print(f"source directory not found: {source}", file=sys.stderr)
        return 2
    scan = scan_source(source)

    if args.json:
        aggregates = aggregate_inventory(scan.targets)
        payload = {
            "title": args.title,
            "source": str(source),
            "scanned": scan.scanned,
            "aggregates": aggregates,
            "missing_cpc": [str(p) for p in scan.missing_cpc],
            "parse_errors": [
                {"path": str(p), "reason": reason} for p, reason in scan.parse_errors
            ],
        }
        body = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    else:
        body = format_aggregate_report(
            scan, title=args.title, source_label=str(source)
        )
        if not body.endswith("\n"):
            body += "\n"

    if args.output:
        out_path = Path(args.output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(body, encoding="utf-8")
        print(f"wrote {out_path}")
    else:
        sys.stdout.write(body)

    return 0


if __name__ == "__main__":
    sys.exit(main())
