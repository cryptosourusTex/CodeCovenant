"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.piranha                    ║
# ║ purpose:      CLI front end for the Piranha Lab. Requires    ║
# ║               an explicit sandbox path and the               ║
# ║               --i-understand-piranha-is-destructive flag     ║
# ║               before it will run. Writes every artifact      ║
# ║               strictly inside the sandbox.                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source directory, sandbox root, engine config, rounds    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit 0 on completion, 2 on bad CLI input, 3 when the     ║
# ║     safety confirmation flag is missing                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must refuse to run without the confirmation flag         ║
# ║   - Must reject sandbox roots that overlap the source        ║
# ║   - External engines require an explicit --engine-command;   ║
# ║     no engine bypasses the gate or the confirmation flag     ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - piranha_lab_report.md is always written on success       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Copies source into sandbox                               ║
# ║   - Spawns engine subprocesses                               ║
# ║   - Writes ledger, proposals, champion state, report         ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a --force or --no-safety flag                 ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] loud confirmation UX                           ║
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

from code_covenant.piranha.lab import LabConfig, run_lab
from code_covenant.piranha.policy import (
    BUILTIN_UTILITY_METRICS,
    RISK_ORDER,
    UtilityPolicy,
)
from code_covenant.piranha.sandbox import SandboxError
from code_covenant.portfolio.engines import make_engine
from code_covenant.portfolio.scope import ScopeFilter

_CONFIRM_FLAG = "--i-understand-piranha-is-destructive"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-piranha",
        description=(
            "Run aggressive, sandbox-only optimisation rounds. Copies your "
            "source into an isolated workspace and optimises there."
        ),
    )
    parser.add_argument("source", help="Source directory to mirror into the sandbox.")
    parser.add_argument(
        "--sandbox-root",
        required=True,
        help="Absolute sandbox workspace (must NOT overlap source).",
    )
    parser.add_argument(
        _CONFIRM_FLAG,
        dest="confirm",
        action="store_true",
        help="Required: acknowledges the sandbox is destructive.",
    )
    parser.add_argument(
        "--allow-repo-root",
        action="store_true",
        help="Allow the source to be a git repo root (default: refuse).",
    )
    parser.add_argument(
        "--engine",
        choices=["utility", "shell", "model", "codex", "claude-code"],
        default="utility",
        help="Proposal engine. 'utility' is the default trusted AST mutator; "
        "every other choice requires an explicitly supplied confined CLI.",
    )
    parser.add_argument(
        "--engine-command",
        default="",
        help="Required command template for shell/model/codex/claude-code. "
        "The utility engine accepts none; no fake default is shipped.",
    )
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--max-attempts-per-round", type=int, default=None)
    parser.add_argument(
        "--test-command",
        default=None,
        help="Required immutable behavior oracle. Must be an explicit Python "
        "command: python FILE, python -m MODULE, or python -m pytest.",
    )
    parser.add_argument(
        "--benchmark-command",
        default=None,
        help="Optional hard-gate benchmark, run in a separate confined cell.",
    )
    parser.add_argument("--engine-timeout", type=float, default=60.0)
    parser.add_argument("--gate-timeout", type=float, default=60.0)
    parser.add_argument("--module", action="append", default=[])
    parser.add_argument("--cohort", action="append", default=[])
    parser.add_argument("--max-risk", choices=tuple(RISK_ORDER), default=None)
    parser.add_argument("--min-risk", choices=tuple(RISK_ORDER), default=None)
    parser.add_argument(
        "--require-improvement",
        action="store_true",
        help="Also require benchmark metrics to strictly beat the most recent "
        "merged benchmark baseline for this module (Autoresearch ratchet).",
    )
    parser.add_argument(
        "--minimize",
        action="append",
        default=[],
        metavar="METRIC",
        help="Mark a metric as 'smaller is better' for the improvement check. Repeatable.",
    )
    parser.add_argument(
        "--utility-metric",
        action="append",
        choices=sorted(BUILTIN_UTILITY_METRICS),
        default=[],
        help="Trusted built-in metric required for promotion. Repeatable. "
        "Defaults to source_bytes, branch_nodes, and bytecode_instructions.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if not args.confirm:
        print(
            f"refusing to run without {_CONFIRM_FLAG}",
            file=sys.stderr,
        )
        return 3

    source = Path(args.source).resolve()
    sandbox = Path(args.sandbox_root).resolve()
    if not source.exists() or not source.is_dir():
        print(f"source directory not found: {source}", file=sys.stderr)
        return 2
    if not args.test_command:
        print(
            "refusing to run without --test-command: Piranha promotion requires "
            "an immutable behavior oracle",
            file=sys.stderr,
        )
        return 2
    try:
        engine = make_engine(args.engine, command_template=args.engine_command)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    scope = ScopeFilter(
        modules=list(args.module),
        cohorts=list(args.cohort),
        max_risk=args.max_risk,
        min_risk=args.min_risk,
    )
    required_metrics = frozenset(
        args.utility_metric or ("source_bytes", "branch_nodes", "bytecode_instructions")
    )
    utility_policy = UtilityPolicy(
        required_metrics=required_metrics,
        minimize_metrics=frozenset(BUILTIN_UTILITY_METRICS),
    )
    config = LabConfig(
        source_root=source,
        sandbox_root=sandbox,
        engine=engine,
        confirm_sandbox_destructive=True,
        rounds=args.rounds,
        duration_s=args.duration,
        max_attempts_per_round=args.max_attempts_per_round,
        scope=scope,
        test_command=args.test_command,
        benchmark_command=args.benchmark_command,
        engine_timeout_s=args.engine_timeout,
        gate_timeout_s=args.gate_timeout,
        allow_repo_root=args.allow_repo_root,
        require_metric_improvement=args.require_improvement,
        minimize_metrics=frozenset(args.minimize),
        utility_policy=utility_policy,
        require_process_confinement=True,
    )
    try:
        result = run_lab(config)
    except SandboxError as exc:
        print(f"sandbox error: {exc}", file=sys.stderr)
        return 2
    _print_summary(result)
    return 0


def _print_summary(result) -> None:
    print(f"sandbox:     {result.layout.root}")
    print(f"rounds:      {result.rounds_completed}")
    print(f"attempts:    {result.total_attempts}")
    print(f"merges:      {result.total_merges}")
    print(
        f"champions:   {len([s for s in result.champion_table.entries.values() if s.champion_proposal_id])}"
    )
    print(f"best chain:  {len(result.lineage.best_lineage)} step(s)")
    print(f"worst chain: {len(result.lineage.worst_lineage)} reject(s)")
    print(f"report:      {result.report_path}")


if __name__ == "__main__":
    sys.exit(main())
