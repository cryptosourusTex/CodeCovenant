"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.decanter                   ║
# ║ purpose:      CLI front end for DECANTER. Scans a source     ║
# ║               tree, classifies every section into a hook     ║
# ║               level, proposes passive-observation hooks for  ║
# ║               the safe levels, and emits agent_native_map    ║
# ║               and decanter_report artifacts.                 ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source directory                                         ║
# ║   - optional --output, --exclude                             ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit 0 on completion, 2 on bad CLI input                 ║
# ║   - Summary printed to stdout                                ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never modify the source tree                        ║
# ║   - Must not add a flag that inserts hooks                   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Both artifacts are written on every successful run       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files                                       ║
# ║   - Writes to the output directory                           ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a --insert or --apply flag                    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] compact summary output                         ║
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
import sys
from collections import Counter
from pathlib import Path

from code_covenant.decanter.levels import HOOK_LEVEL_NAMES
from code_covenant.decanter.pipeline import DecanterConfig, run_decanter


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-decanter",
        description=(
            "Classify every section of a source tree into agent-hook "
            "levels 0–6 and emit agent_native_map.json plus "
            "decanter_report.md."
        ),
    )
    parser.add_argument("source", help="Directory to scan.")
    parser.add_argument(
        "--output",
        default=".code_covenant/decanter",
        help="Output directory for artifacts (default: .code_covenant/decanter).",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Extra path fragment to exclude (repeatable).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = Path(args.source).resolve()
    if not source.exists() or not source.is_dir():
        print(f"source directory not found: {source}", file=sys.stderr)
        return 2

    config = DecanterConfig(
        source_root=source,
        output_dir=Path(args.output).resolve(),
        excludes=tuple(args.exclude),
    )
    result = run_decanter(config)
    _print_summary(result)
    return 0


def _print_summary(result) -> None:
    level_counts: Counter[int] = Counter(c.hook_level for c in result.candidates)
    prohibited = sum(1 for c in result.candidates if c.prohibited)
    passive_ready = sum(1 for c in result.candidates if c.passive_hook_safe)
    tool_surface = sum(1 for c in result.candidates if c.tool_surface_candidate)
    print(f"candidates:        {len(result.candidates)}")
    for level, name in HOOK_LEVEL_NAMES.items():
        print(f"  level {level} ({name}): {level_counts.get(level, 0)}")
    print(f"prohibited zones:  {prohibited}")
    print(f"passive-hook safe: {passive_ready}")
    print(f"tool-surface cand: {tool_surface}")
    print(f"agent_native_map:  {result.agent_native_map_path}")
    print(f"report:            {result.report_path}")


if __name__ == "__main__":
    sys.exit(main())
