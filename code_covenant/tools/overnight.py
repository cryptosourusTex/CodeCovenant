"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.overnight                  ║
# ║ purpose:      CLI for the end-to-end overnight orchestrator. ║
# ║               Sandboxes a repo, contractizes + analyses it,  ║
# ║               then runs portfolio passes under the           ║
# ║               improvement-aware ratchet until --until or     ║
# ║               --duration is reached.                         ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source dir, sandbox-root, deadline, engine + benchmark   ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit 0 on completion, 2 on bad CLI input,                ║
# ║     3 when the safety flag is missing                        ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Refuse to run without                                    ║
# ║     --i-understand-overnight-modifies-its-sandbox            ║
# ║   - Never modify the source repo                             ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - overnight_summary.md is always written on success        ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Materialises the sandbox; spawns engine subprocesses;    ║
# ║     writes ledger and artifacts                              ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not allow a flag that bypasses confirm_destructive    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable summary on stdout                     ║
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
from datetime import UTC, datetime
from pathlib import Path

from code_covenant.overnight import run_overnight
from code_covenant.overnight_config import OvernightConfig, parse_deadline
from code_covenant.piranha.sandbox import SandboxError

_CONFIRM_FLAG = "--i-understand-overnight-modifies-its-sandbox"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-overnight",
        description=(
            "Sandbox a repo, contractize + analyse it, then run portfolio "
            "passes under the improvement-aware merge gate until the "
            "configured deadline. Source repo is never modified."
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
    deadline_group = parser.add_mutually_exclusive_group(required=True)
    deadline_group.add_argument(
        "--until",
        help="Wall-clock deadline: HH:MM (today/tomorrow). E.g. --until 05:00.",
    )
    deadline_group.add_argument(
        "--duration",
        help="Relative deadline: +Nh / +Nm / +Ns. E.g. --duration +6h.",
    )
    parser.add_argument(
        "--engine", choices=["shell", "codex", "claude-code"], default="shell"
    )
    parser.add_argument("--engine-command", required=True)
    parser.add_argument("--benchmark-command", default=None)
    parser.add_argument("--predictor-llm-command", default=None)
    parser.add_argument("--predictor-llm-timeout", type=float, default=60.0)
    parser.add_argument(
        "--no-require-improvement",
        action="store_true",
        help="Disable the improvement ratchet (default: ratchet ON).",
    )
    parser.add_argument(
        "--minimize",
        action="append",
        default=[],
        metavar="METRIC",
        help="Mark a metric as 'smaller is better'. Repeatable.",
    )
    parser.add_argument("--super-cohort", default="overnight_run")
    parser.add_argument("--max-attempts", type=int, default=None)
    parser.add_argument("--engine-timeout", type=float, default=120.0)
    parser.add_argument("--gate-timeout", type=float, default=120.0)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if not args.confirm:
        print(f"refusing to run without {_CONFIRM_FLAG}", file=sys.stderr)
        return 3

    source = Path(args.source).resolve()
    sandbox = Path(args.sandbox_root).resolve()
    if not source.exists() or not source.is_dir():
        print(f"source directory not found: {source}", file=sys.stderr)
        return 2

    deadline_spec = args.until or args.duration
    try:
        deadline = parse_deadline(deadline_spec)
    except ValueError as exc:
        print(f"deadline error: {exc}", file=sys.stderr)
        return 2

    config = OvernightConfig(
        source_root=source,
        sandbox_root=sandbox,
        deadline=deadline,
        confirm_destructive=True,
        super_cohort=args.super_cohort,
        engine_kind=args.engine,
        engine_command=args.engine_command,
        benchmark_command=args.benchmark_command,
        predictor_llm_command=args.predictor_llm_command,
        predictor_llm_timeout_s=args.predictor_llm_timeout,
        require_metric_improvement=not args.no_require_improvement,
        minimize_metrics=frozenset(args.minimize),
        max_attempts=args.max_attempts,
        engine_timeout_s=args.engine_timeout,
        gate_timeout_s=args.gate_timeout,
        allow_repo_root=args.allow_repo_root,
    )

    seconds_remaining = (deadline - datetime.now(UTC)).total_seconds()
    print(f"deadline:    {deadline.isoformat()} ({seconds_remaining:.0f}s remaining)")

    try:
        result = run_overnight(config)
    except SandboxError as exc:
        print(f"sandbox error: {exc}", file=sys.stderr)
        return 2
    _print_summary(result)
    return 0


def _print_summary(result) -> None:
    print(f"sandbox:     {result.sandbox_root}")
    print(f"duration:    {result.duration_s:.1f}s")
    print(f"contractize: {result.contractize_files} file(s)")
    print(f"decanter:    {result.decanter_candidates} candidate(s)")
    print(f"attempts:    {result.lab_attempts}")
    print(f"merges:      {result.lab_merges}")
    print(f"next run:    {result.next_run_kind} — {result.next_run_rationale}")
    print(f"summary:     {result.summary_path}")


if __name__ == "__main__":
    sys.exit(main())
