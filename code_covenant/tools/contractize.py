"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.contractize                ║
# ║ purpose:      Command-line front end for the contractize     ║
# ║               pipeline. Runs an analysis + draft pass and    ║
# ║               writes cpc_inventory.json, manifest.json, and  ║
# ║               report.md into the configured output dir.      ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source: str (file or directory)                          ║
# ║   - --output: str (default .code_covenant/contractize)       ║
# ║   - --mode: {inventory, annotate}                            ║
# ║   - --super-cohort, --default-cohort, --project-root         ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Exit code: 0 on success, 1 on per-file failure           ║
# ║   - Stdout: summary line per file                            ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never modify source files directly in this phase    ║
# ║   - Must return non-zero if any file failed to process       ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Source tree is read-only throughout the run              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files                                       ║
# ║   - Writes into the output directory                         ║
# ║   - Prints to stdout/stderr                                  ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not introduce a --in-place flag without review        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable summary output                        ║
# ║   - [robustness] continue through per-file failures          ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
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

from code_covenant.contractize.pipeline import ContractizeConfig, contractize_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-covenant-contractize",
        description=(
            "Scan a Python source tree, emit draft CPC headers for every "
            "discrete section, and write manifest, inventory, and report."
        ),
    )
    parser.add_argument("source", help="File or directory to contractize.")
    parser.add_argument(
        "--output",
        default=".code_covenant/contractize",
        help="Directory for output artifacts (default: .code_covenant/contractize).",
    )
    parser.add_argument(
        "--mode",
        choices=["inventory", "annotate"],
        default="inventory",
        help="inventory: emit JSON only. annotate: also write annotated files.",
    )
    parser.add_argument(
        "--super-cohort",
        default="unassigned_super_cohort",
        help="Super-cohort label for all generated CPCs.",
    )
    parser.add_argument(
        "--default-cohort",
        default=None,
        help="Cohort label for all generated CPCs (default: derived from path).",
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="Project root used to derive module prefixes (default: auto).",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress per-file output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    source = Path(args.source).resolve()
    if not source.exists():
        print(f"source does not exist: {source}", file=sys.stderr)
        return 2

    config = ContractizeConfig(
        source=source,
        output=Path(args.output).resolve(),
        mode=args.mode,
        super_cohort=args.super_cohort,
        default_cohort=args.default_cohort,
        project_root=Path(args.project_root).resolve() if args.project_root else None,
    )
    result = contractize_path(config)

    failing = [f for f in result.files if f.errors]
    if not args.quiet:
        for entry in result.files:
            status = "FAIL" if entry.errors else "ok  "
            print(f"{status} {entry.path} ({len(entry.section_cpcs)} sections)")

    print(f"\ninventory: {result.inventory_path}")
    print(f"manifest:  {result.manifest_path}")
    print(f"report:    {result.report_path}")
    print(f"total files: {len(result.files)}, failing: {len(failing)}")
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
