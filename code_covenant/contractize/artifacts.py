"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize.artifacts            ║
# ║ purpose:      Serialize the output of a contractize run:     ║
# ║               cpc_inventory.json, manifest.json, and         ║
# ║               report.md. Keeps I/O concerns isolated from    ║
# ║               the orchestration in pipeline.py.              ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - file_results: list of ContractizeFileResult              ║
# ║   - config: ContractizeConfig                                ║
# ║   - output_dir: Path                                         ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Paths to the written artifact files                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must write only inside the given output directory        ║
# ║   - Must produce stable JSON (indented, deterministic order) ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Inventory entries come from file and section CPC dicts   ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes files under the output directory                  ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not write outside the output directory                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep writers small and obvious                 ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contractize                                    ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from code_covenant.contractize.pipeline import (
        ContractizeConfig,
        ContractizeFileResult,
    )


def write_inventory(
    files: "list[ContractizeFileResult]", output_dir: Path
) -> Path:
    entries: list[dict[str, Any]] = []
    for file_result in files:
        if file_result.file_cpc:
            entries.append(file_result.file_cpc)
        for cpc in file_result.section_cpcs.values():
            entries.append(cpc)
    path = output_dir / "cpc_inventory.json"
    path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
    return path


def write_manifest(
    files: "list[ContractizeFileResult]",
    config: "ContractizeConfig",
) -> Path:
    manifest = {
        "version": "1.0",
        "super_cohort": config.super_cohort,
        "source": str(config.source),
        "mode": config.mode,
        "total_files": len(files),
        "total_cpcs": sum(1 if f.file_cpc else 0 for f in files)
        + sum(len(f.section_cpcs) for f in files),
        "files": [
            {
                "path": str(f.path),
                "module_prefix": f.module_prefix,
                "section_count": len(f.section_cpcs),
                "annotated_path": str(f.annotated_path) if f.annotated_path else None,
                "ast_preserved": f.ast_preserved,
                "compile_ok": f.compile_ok,
                "warnings": f.warnings,
                "errors": f.errors,
            }
            for f in files
        ],
    }
    path = config.output / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def write_report(
    files: "list[ContractizeFileResult]",
    config: "ContractizeConfig",
) -> Path:
    lines: list[str] = [
        "# Contractize Report",
        "",
        f"**Source:** `{config.source}`",
        f"**Mode:** {config.mode}",
        f"**Super-cohort:** {config.super_cohort}",
        f"**Files:** {len(files)}",
        "",
    ]
    ok = [f for f in files if not f.errors]
    failed = [f for f in files if f.errors]
    lines.append(f"**OK:** {len(ok)}    **Failing:** {len(failed)}")
    lines.append("")
    for entry in files:
        lines.extend(_file_report_lines(entry))
    path = config.output / "report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _file_report_lines(entry: "ContractizeFileResult") -> list[str]:
    lines: list[str] = [
        f"## {entry.path}",
        f"- module prefix: `{entry.module_prefix}`",
        f"- sections: {len(entry.section_cpcs)}",
        f"- AST preserved: {entry.ast_preserved}",
        f"- compile ok: {entry.compile_ok}",
    ]
    if entry.warnings:
        lines.append("- warnings:")
        for warning in entry.warnings:
            lines.append(f"  - {warning}")
    if entry.errors:
        lines.append("- errors:")
        for error in entry.errors:
            lines.append(f"  - {error}")
    lines.append("")
    return lines
