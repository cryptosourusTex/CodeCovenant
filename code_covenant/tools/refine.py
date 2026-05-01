"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.refine                     ║
# ║ purpose:      CLI front end for LLM-driven CPC refinement.   ║
# ║               Reads the first CPC from a source file, asks   ║
# ║               an LLM (via ShellLLMAdapter) for refinements,  ║
# ║               and prints or writes the merged dict.          ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source: Python file with a CPC                           ║
# ║   - --llm-command: shell command that reads stdin (the       ║
# ║     prompt) and prints the response                          ║
# ║   - --output: optional file to write the refined CPC JSON    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit 0 on success, 1 if validator finds issues, 2 on     ║
# ║     bad CLI input                                            ║
# ║   - Refined CPC dict on stdout (or in --output file)         ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never modify the source file                        ║
# ║   - Must surface validator issues without merging changes    ║
# ║   - Must never auto-overwrite a CPC; output is review-only   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output JSON is sorted and deterministic                  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads the source file                                    ║
# ║   - Spawns the LLM subprocess                                ║
# ║   - Writes to stdout or --output                             ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a flag that writes back into the source       ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable JSON output                           ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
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

from code_covenant.contracts.parser import parse_first_cpc
from code_covenant.llm import ShellLLMAdapter
from code_covenant.refine import refine_cpc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-refine",
        description=(
            "Ask an LLM to refine the editable fields of a draft CPC against "
            "the source it describes. Writes the merged CPC for review; never "
            "modifies the source file."
        ),
    )
    parser.add_argument("source", help="Python source file containing a CPC.")
    parser.add_argument(
        "--llm-command",
        required=True,
        help="Shell command that reads the prompt from stdin and prints the "
        "response. Example: 'claude -p' or 'codex exec'.",
    )
    parser.add_argument(
        "--llm-timeout",
        type=float,
        default=60.0,
        help="LLM subprocess timeout in seconds (default: 60).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Write the refined CPC JSON to this file (default: stdout).",
    )
    parser.add_argument(
        "--changes-only",
        action="store_true",
        help="Output only the LLM-proposed changes instead of the merged CPC.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    source_path = Path(args.source).resolve()
    if not source_path.exists() or not source_path.is_file():
        print(f"source file not found: {source_path}", file=sys.stderr)
        return 2

    text = source_path.read_text(encoding="utf-8")
    cpc = parse_first_cpc(text)
    if cpc is None or not cpc.get("module"):
        print(f"no CPC found in {source_path}", file=sys.stderr)
        return 2

    llm = ShellLLMAdapter(
        command_template=args.llm_command,
        timeout_s=args.llm_timeout,
    )
    result = refine_cpc(cpc=cpc, source=text, llm=llm)
    if result.error:
        print(f"refine failed: {result.error}", file=sys.stderr)
        return 1

    payload = result.changes if args.changes_only else result.cpc
    body = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.output:
        out_path = Path(args.output).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(body, encoding="utf-8")
        print(f"wrote {out_path}")
    else:
        sys.stdout.write(body)

    if result.issues:
        print(
            f"\nvalidator flagged {len(result.issues)} issue(s):",
            file=sys.stderr,
        )
        for issue in result.issues:
            print(f"  {issue}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
