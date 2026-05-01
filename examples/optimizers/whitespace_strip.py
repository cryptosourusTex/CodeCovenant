"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       examples.optimizers.whitespace_strip           ║
# ║ purpose:      Smoke-test optimizer for `code-covenant        ║
# ║               overnight`. Strips trailing whitespace from    ║
# ║               every line of --before and writes to --after.  ║
# ║               AST-equivalent; useful for validating the      ║
# ║               orchestrator chain without invoking an LLM.    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - --before, --after (paths)                                ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - --after written with trailing whitespace stripped         ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not modify --before                                 ║
# ║   - Output must be valid Python (preserved by line-only ops) ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Identical semantics; only trailing whitespace removed    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes --after                                           ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not perform structural changes                        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one obvious transformation                     ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       optimizers                                     ║
# ║ super_cohort: code_covenant_examples                         ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import pathlib


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="whitespace_strip",
        description="Trailing-whitespace-strip optimizer (smoke-test only).",
    )
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args()

    src = pathlib.Path(args.before).read_text(encoding="utf-8")
    stripped = "\n".join(line.rstrip() for line in src.splitlines())
    if not stripped.endswith("\n"):
        stripped += "\n"
    pathlib.Path(args.after).write_text(stripped, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
