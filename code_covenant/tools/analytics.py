"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.analytics                  ║
# ║ purpose:      CLI front end for the Phase 11 analytics       ║
# ║               pipeline. Reads a ledger.jsonl and writes the  ║
# ║               four artifacts: engine comparison, Pareto      ║
# ║               frontier, noise-floor report, recommended next ║
# ║               run.                                           ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - ledger path, output dir, optional known targets file     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit 0 on success, 2 on bad CLI input                    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never write back into the ledger                    ║
# ║   - Must produce every artifact even for an empty ledger     ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Artifact paths are printed on success                    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads the ledger file                                    ║
# ║   - Writes four artifacts under the output directory         ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add flags that mutate the ledger                  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] single-purpose CLI                             ║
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
import sys
from pathlib import Path

from code_covenant.analytics.pipeline import run_analytics


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-analytics",
        description=(
            "Build Phase 11 analytics artifacts from a ledger.jsonl: "
            "engine comparison, Pareto frontier, noise-floor verdicts, "
            "and a recommended next run. "
            "Note: pareto_frontier.json considers MERGED proposals only; "
            "a review-mode-only run will produce an empty frontier."
        ),
    )
    parser.add_argument("ledger", help="Path to ledger.jsonl.")
    parser.add_argument(
        "--output",
        default=".code_covenant/analytics",
        help="Output directory for artifacts (default: .code_covenant/analytics).",
    )
    parser.add_argument(
        "--known-targets",
        default=None,
        help="Optional newline-delimited file listing modules in scope (used to "
        "detect unvisited targets for Survey recommendations).",
    )
    parser.add_argument(
        "--minimize",
        action="append",
        default=[],
        help="Metric name where a smaller value is better. Repeatable.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ledger_path = Path(args.ledger).resolve()
    if not ledger_path.exists() or not ledger_path.is_file():
        print(f"ledger file not found: {ledger_path}", file=sys.stderr)
        return 2

    output_dir = Path(args.output).resolve()
    known_targets: set[str] | None = None
    if args.known_targets:
        targets_path = Path(args.known_targets).resolve()
        if not targets_path.exists():
            print(f"known-targets file not found: {targets_path}", file=sys.stderr)
            return 2
        known_targets = {
            line.strip()
            for line in targets_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
    minimize = frozenset(args.minimize)

    result = run_analytics(
        ledger_path,
        output_dir,
        known_targets=known_targets,
        minimize_metrics=minimize,
    )
    _print_summary(result)
    return 0


def _print_summary(result) -> None:
    print(f"entries:       {result.total_entries}")
    print(f"engines:       {', '.join(sorted(result.engine_summary)) or '(none)'}")
    print(f"frontier pts:  {sum(1 for p in result.pareto_points if p.on_frontier)}")
    print(f"noise metrics: {len(result.noise_verdicts)}")
    print(f"next run:      {result.recommendation.kind}")
    print(f"  rationale:   {result.recommendation.rationale}")
    print(f"engine_comparison: {result.engine_comparison_path}")
    print(f"pareto_frontier:   {result.pareto_frontier_path}")
    print(f"noise_floor:       {result.noise_floor_path}")
    print(f"next_run:          {result.recommended_next_run_path}")


if __name__ == "__main__":
    sys.exit(main())
