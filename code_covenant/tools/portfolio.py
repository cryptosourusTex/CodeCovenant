"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.portfolio                  ║
# ║ purpose:      CLI entry point for the timeboxed portfolio    ║
# ║               runner. Translates flags into a                ║
# ║               PortfolioConfig, invokes run_portfolio, and    ║
# ║               prints a one-screen summary with the paths of  ║
# ║               the three generated artifacts.                 ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - argv list                                                ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit code 0 on any run that completes; 2 on bad CLI      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never auto-merge unless --merge-mode is 'auto'      ║
# ║   - Must print the artifact paths                            ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Brief, heatmap, and analytics are always written         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Invokes the gate pipeline (which may modify target files ║
# ║     when merge_mode is 'auto' and the proposal passes)       ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a --yolo flag that skips the gate             ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable summary output                        ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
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

from code_covenant.portfolio.engines import make_engine
from code_covenant.portfolio.runner import PortfolioConfig, run_portfolio
from code_covenant.portfolio.scope import ScopeFilter


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-portfolio",
        description="Timeboxed portfolio runner: scan, schedule, propose, gate.",
    )
    parser.add_argument("source", help="Project source root to scan for targets.")
    parser.add_argument(
        "--output",
        default=".code_covenant/portfolio",
        help="Output directory for brief, heatmap, analytics, engine workdirs.",
    )
    parser.add_argument(
        "--proposals-dir",
        default=None,
        help="Directory for proposal folders (default: <output>/proposals).",
    )
    parser.add_argument(
        "--ledger",
        default=None,
        help="Ledger path (default: <output>/ledger.jsonl).",
    )
    parser.add_argument(
        "--engine",
        choices=["shell", "codex", "claude-code"],
        default="shell",
        help="Proposal engine to use.",
    )
    parser.add_argument(
        "--engine-command",
        default="",
        help="Command template for the shell engine. Placeholders: {target}, {before}, {after}, {cpc}, {program}, {workdir}.",
    )
    parser.add_argument("--duration", type=float, default=600.0, help="Run duration (seconds).")
    parser.add_argument("--max-attempts", type=int, default=None, help="Stop after N attempts.")
    parser.add_argument(
        "--merge-mode",
        choices=["auto", "review", "never"],
        default="review",
        help="Merge policy passed to the gate (default: review).",
    )
    parser.add_argument("--test-command", default=None, help="Test command for the gate.")
    parser.add_argument("--benchmark-command", default=None, help="Benchmark command for the gate.")
    parser.add_argument("--gate-timeout", type=float, default=120.0, help="Gate timeout seconds.")
    parser.add_argument("--engine-timeout", type=float, default=120.0, help="Engine timeout seconds.")
    parser.add_argument("--project-cwd", default=None, help="cwd for test/benchmark commands.")
    parser.add_argument(
        "--module",
        action="append",
        default=[],
        help="Module glob(s) to include (repeatable).",
    )
    parser.add_argument("--cohort", action="append", default=[], help="Cohort filter (repeatable).")
    parser.add_argument(
        "--super-cohort",
        action="append",
        default=[],
        dest="super_cohorts",
        help="Super-cohort filter (repeatable).",
    )
    parser.add_argument("--max-risk", default=None, help="Maximum allowed risk level.")
    parser.add_argument("--min-risk", default=None, help="Minimum allowed risk level.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    source = Path(args.source).resolve()
    if not source.exists() or not source.is_dir():
        print(f"source directory not found: {source}", file=sys.stderr)
        return 2

    output = Path(args.output).resolve()
    proposals_dir = (
        Path(args.proposals_dir).resolve()
        if args.proposals_dir
        else output / "proposals"
    )
    ledger_path = (
        Path(args.ledger).resolve() if args.ledger else output / "ledger.jsonl"
    )

    try:
        engine = make_engine(args.engine, command_template=args.engine_command)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    scope = ScopeFilter(
        modules=list(args.module),
        cohorts=list(args.cohort),
        super_cohorts=list(args.super_cohorts),
        max_risk=args.max_risk,
        min_risk=args.min_risk,
    )

    config = PortfolioConfig(
        source_root=source,
        output_dir=output,
        proposals_dir=proposals_dir,
        ledger_path=ledger_path,
        engine=engine,
        duration_s=args.duration,
        max_attempts=args.max_attempts,
        merge_mode=args.merge_mode,
        scope=scope,
        test_command=args.test_command,
        benchmark_command=args.benchmark_command,
        gate_timeout_s=args.gate_timeout,
        engine_timeout_s=args.engine_timeout,
        project_cwd=Path(args.project_cwd).resolve() if args.project_cwd else None,
    )
    result = run_portfolio(config)
    _print_summary(result, output)
    return 0


def _print_summary(result, output: Path) -> None:
    merges = sum(1 for a in result.attempts if a.decision == "merge")
    reviews = sum(1 for a in result.attempts if a.decision == "review")
    rejects = sum(1 for a in result.attempts if a.decision == "reject")
    engine_errs = sum(1 for a in result.attempts if not a.engine_ok)
    print(f"duration:  {result.duration_s:.1f}s")
    print(f"targets:   {len(result.targets)}")
    print(f"attempts:  {len(result.attempts)}")
    print(f"merges:    {merges}")
    print(f"reviews:   {reviews}")
    print(f"rejects:   {rejects}")
    print(f"engine_errors: {engine_errs}")
    print(f"brief:     {result.brief_path}")
    print(f"heatmap:   {result.heatmap_path}")
    print(f"analytics: {result.analytics_path}")


if __name__ == "__main__":
    sys.exit(main())
