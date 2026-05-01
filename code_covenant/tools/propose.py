"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.propose                    ║
# ║ purpose:      Command-line front end for the proposal gate.  ║
# ║               Evaluates a proposed change to a target file   ║
# ║               against all configured gates, writes the       ║
# ║               proposal folder and ledger entry, and          ║
# ║               optionally merges or rolls back.               ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - subcommand: evaluate | rollback                          ║
# ║   - target, after, proposals_dir, ledger, commands, mode     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit code 0 on merge or review, 1 on reject, 2 on bad    ║
# ║     CLI input                                                ║
# ║   - Stdout summary of the decision                           ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never merge without delegating to the pipeline      ║
# ║   - Must only touch files inside the configured directories  ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Ledger is always updated when evaluate runs              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads and may write the target file                      ║
# ║   - Writes to proposals_dir and ledger_path                  ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add an "auto-merge-ignoring-review" flag          ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable decision summary                      ║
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

from code_covenant.gate.pipeline import (
    ProposalConfig,
    evaluate_proposal,
    rollback_proposal,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-propose",
        description="Evaluate a proposed source change against the proposal gate.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    ev = sub.add_parser("evaluate", help="Evaluate a proposed change.")
    ev.add_argument("target", help="Path to the target source file.")
    ev.add_argument(
        "--after",
        required=True,
        help="Path to the file containing the proposed new source.",
    )
    ev.add_argument(
        "--proposals-dir",
        default="proposals",
        help="Directory to hold proposal folders (default: proposals/).",
    )
    ev.add_argument(
        "--ledger",
        default="ledger.jsonl",
        help="Path to the append-only ledger.jsonl (default: ledger.jsonl).",
    )
    ev.add_argument("--test-command", default=None, help="Shell command for tests.")
    ev.add_argument("--benchmark-command", default=None, help="Shell command for benchmark.")
    ev.add_argument("--cwd", default=None, help="Working dir for test/benchmark commands.")
    ev.add_argument(
        "--merge-mode",
        choices=["auto", "review", "never"],
        default="review",
        help="Merge policy (default: review).",
    )
    ev.add_argument("--rationale", default="", help="Human-readable rationale.")
    ev.add_argument("--timeout", type=float, default=120.0, help="Gate timeout seconds.")

    rb = sub.add_parser("rollback", help="Roll back a previous merge.")
    rb.add_argument("module", help="Dotted module name used in the proposal folder.")
    rb.add_argument("proposal_id", help="Proposal ID to restore.")
    rb.add_argument("target", help="Target file to restore into.")
    rb.add_argument(
        "--proposals-dir",
        default="proposals",
        help="Directory holding the proposal folders.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.subcommand == "evaluate":
        return _cmd_evaluate(args)
    if args.subcommand == "rollback":
        return _cmd_rollback(args)
    return 2


def _cmd_evaluate(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    after_path = Path(args.after).resolve()
    if not target.exists():
        print(f"target not found: {target}", file=sys.stderr)
        return 2
    if not after_path.exists():
        print(f"after file not found: {after_path}", file=sys.stderr)
        return 2
    config = ProposalConfig(
        target_path=target,
        after_source=after_path.read_text(encoding="utf-8"),
        proposals_dir=Path(args.proposals_dir).resolve(),
        ledger_path=Path(args.ledger).resolve(),
        test_command=args.test_command,
        benchmark_command=args.benchmark_command,
        cwd=Path(args.cwd).resolve() if args.cwd else None,
        merge_mode=args.merge_mode,
        rationale=args.rationale,
        timeout_s=args.timeout,
    )
    result = evaluate_proposal(config)
    _print_summary(result)
    return 1 if result.decision == "reject" else 0


def _cmd_rollback(args: argparse.Namespace) -> int:
    try:
        rollback_proposal(
            Path(args.proposals_dir).resolve(),
            args.module,
            args.proposal_id,
            Path(args.target).resolve(),
        )
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"restored {args.target} from proposal {args.module}/{args.proposal_id}")
    return 0


def _print_summary(result) -> None:
    print(f"proposal_id: {result.proposal_id}")
    print(f"module:      {result.module}")
    print(f"folder:      {result.folder}")
    print(f"decision:    {result.decision}  ({result.reason})")
    print(f"merged:      {result.merged}")
    print(f"risk:        {result.risk_grade}")
    grades = [g["grade"] for g in result.constraint_grades]
    print(f"constraints: {grades}")


if __name__ == "__main__":
    sys.exit(main())
