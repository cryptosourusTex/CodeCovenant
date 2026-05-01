"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.iterate                    ║
# ║ purpose:      CLI front end for the single-target iterative  ║
# ║               runner. Points an engine at one file, repeats  ║
# ║               propose -> gate attempts until the budget is   ║
# ║               spent or a merge lands, and prints a summary.  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - target file and engine configuration                     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit 0 on any completed run, 2 on bad CLI input          ║
# ║   - Summary printed to stdout                                ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never bypass the gate                               ║
# ║   - Must respect --merge-mode                                ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every attempt lands in the ledger via the gate           ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads and may write the target file via the gate         ║
# ║   - Writes to proposals_dir, ledger, and engine workdirs     ║
# ║   - Spawns engine subprocesses                               ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a flag that forces merge regardless of grade  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable summary                               ║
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

from code_covenant.iterate.runner import IterationConfig, run_iteration
from code_covenant.portfolio.engines import make_engine


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-iterate",
        description=(
            "Run repeated proposal attempts against one target file. Each "
            "attempt is routed through the proposal gate."
        ),
    )
    parser.add_argument("target", help="Path to the target source file.")
    parser.add_argument(
        "--engine",
        choices=["shell", "codex", "claude-code"],
        default="shell",
        help="Proposer engine (default: shell).",
    )
    parser.add_argument(
        "--engine-command",
        default="",
        help="Command template for the shell engine. Placeholders: "
        "{target}, {before}, {after}, {cpc}, {program}, {workdir}.",
    )
    parser.add_argument(
        "--proposals-dir",
        default="proposals",
        help="Directory holding proposal folders (default: proposals/).",
    )
    parser.add_argument(
        "--ledger",
        default="ledger.jsonl",
        help="Append-only ledger path (default: ledger.jsonl).",
    )
    parser.add_argument("--max-attempts", type=int, default=10, help="Attempt cap.")
    parser.add_argument("--duration", type=float, default=600.0, help="Seconds.")
    parser.add_argument(
        "--merge-mode",
        choices=["auto", "review", "never"],
        default="review",
        help="Merge policy passed to the gate (default: review).",
    )
    parser.add_argument("--test-command", default=None, help="Gate test command.")
    parser.add_argument("--benchmark-command", default=None, help="Gate benchmark command.")
    parser.add_argument("--cwd", default=None, help="cwd for test/benchmark commands.")
    parser.add_argument("--gate-timeout", type=float, default=120.0)
    parser.add_argument("--engine-timeout", type=float, default=120.0)
    parser.add_argument(
        "--no-stop-on-merge",
        action="store_true",
        help="Keep iterating even after a successful merge.",
    )
    parser.add_argument("--rationale", default="", help="Rationale stored per attempt.")
    parser.add_argument(
        "--require-improvement",
        action="store_true",
        help="Demote merge -> review unless metric_after strictly beats the most "
        "recent merged baseline for this module (Autoresearch ratchet).",
    )
    parser.add_argument(
        "--minimize",
        action="append",
        default=[],
        metavar="METRIC",
        help="Mark a metric as 'smaller is better' for the improvement check. "
        "Repeatable.",
    )
    parser.add_argument(
        "--predictor-llm-command",
        default=None,
        help="Optional shell command for an LLM predictor. The command must "
        "read the prompt from stdin and print the structured forecast on "
        "stdout. When set, every attempt's ledger entry gets prediction_summary "
        "and attribution_summary populated.",
    )
    parser.add_argument(
        "--predictor-llm-timeout",
        type=float,
        default=60.0,
        help="Predictor LLM subprocess timeout in seconds (default: 60).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    target = Path(args.target).resolve()
    if not target.exists() or not target.is_file():
        print(f"target file not found: {target}", file=sys.stderr)
        return 2
    try:
        engine = make_engine(args.engine, command_template=args.engine_command)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    predictor = None
    if args.predictor_llm_command:
        from code_covenant.llm import ShellLLMAdapter
        from code_covenant.prediction import LLMPredictor

        predictor = LLMPredictor(
            llm=ShellLLMAdapter(
                command_template=args.predictor_llm_command,
                timeout_s=args.predictor_llm_timeout,
            )
        )

    config = IterationConfig(
        target_path=target,
        engine=engine,
        proposals_dir=Path(args.proposals_dir).resolve(),
        ledger_path=Path(args.ledger).resolve(),
        max_attempts=args.max_attempts,
        duration_s=args.duration,
        merge_mode=args.merge_mode,
        test_command=args.test_command,
        benchmark_command=args.benchmark_command,
        cwd=Path(args.cwd).resolve() if args.cwd else None,
        gate_timeout_s=args.gate_timeout,
        engine_timeout_s=args.engine_timeout,
        stop_on_merge=not args.no_stop_on_merge,
        rationale=args.rationale,
        predictor=predictor,
        require_metric_improvement=args.require_improvement,
        minimize_metrics=frozenset(args.minimize),
    )
    result = run_iteration(config)
    _print_summary(result)
    return 0


def _print_summary(result) -> None:
    merges = sum(1 for a in result.attempts if a.merged)
    rejects = sum(1 for a in result.attempts if a.decision == "reject")
    reviews = sum(1 for a in result.attempts if a.decision == "review")
    engine_errors = sum(1 for a in result.attempts if not a.engine_ok)
    print(f"target:    {result.target_path}")
    print(f"module:    {result.module}")
    print(f"duration:  {result.duration_s:.1f}s")
    print(f"attempts:  {len(result.attempts)}")
    print(f"merges:    {merges}")
    print(f"reviews:   {reviews}")
    print(f"rejects:   {rejects}")
    print(f"engine_errors: {engine_errors}")
    print(f"stopped:   {result.stopped_reason}")
    print(f"last decision: {result.last_decision}")


if __name__ == "__main__":
    sys.exit(main())
