"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize.pipeline             ║
# ║ purpose:      Orchestrate the contractize pass over a file   ║
# ║               or directory: scan, draft, optionally          ║
# ║               annotate, verify AST preservation, and emit    ║
# ║               cpc_inventory.json, manifest.json, report.md.  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - config: ContractizeConfig                                ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - ContractizeResult describing artifacts and warnings      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never overwrite a file whose AST would change       ║
# ║   - Must continue past per-file failures, recording them     ║
# ║   - Must create the output directory if absent               ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Inventory entries are keyed by fully-qualified module    ║
# ║   - annotate_output directory mirrors the source tree        ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files                                       ║
# ║   - Writes to the configured output directory                ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not write outside the configured output directory     ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] complete runs even with partial failures    ║
# ║   - [clarity] clear inventory and report                     ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contractize                                    ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from code_covenant.contractize.analyzer import analyze_file
from code_covenant.contractize.artifacts import (
    write_inventory,
    write_manifest,
    write_report,
)
from code_covenant.contractize.drafter import draft_cpc_for_section, draft_file_cpc
from code_covenant.contractize.injector import inject_cpcs_into_source, section_key
from code_covenant.contractize.preserve import ast_equivalent, compile_ok
from code_covenant.contractize.sections import FileAnalysis


@dataclass
class ContractizeConfig:
    """Configuration for a contractize run."""

    source: Path
    output: Path
    super_cohort: str = "unassigned_super_cohort"
    default_cohort: str | None = None
    mode: str = "inventory"
    project_root: Path | None = None


@dataclass
class ContractizeFileResult:
    """Per-file outcome of a contractize pass."""

    path: Path
    module_prefix: str
    file_cpc: dict[str, Any] | None
    section_cpcs: dict[str, dict[str, Any]]
    annotated_path: Path | None = None
    ast_preserved: bool = True
    compile_ok: bool = True
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class ContractizeResult:
    """Aggregate outcome of the contractize pass."""

    files: list[ContractizeFileResult] = field(default_factory=list)
    manifest_path: Path | None = None
    inventory_path: Path | None = None
    report_path: Path | None = None


def contractize_path(config: ContractizeConfig) -> ContractizeResult:
    """Run the contractize pipeline over the configured source path."""
    config.output.mkdir(parents=True, exist_ok=True)
    project_root = _project_root(config)
    targets = _collect_python_files(config.source)
    per_file: list[ContractizeFileResult] = []
    for path in targets:
        per_file.append(_process_file(path, project_root, config))
    inventory_path = write_inventory(per_file, config.output)
    manifest_path = write_manifest(per_file, config)
    report_path = write_report(per_file, config)
    return ContractizeResult(
        files=per_file,
        inventory_path=inventory_path,
        manifest_path=manifest_path,
        report_path=report_path,
    )


def _process_file(
    path: Path, project_root: Path, config: ContractizeConfig
) -> ContractizeFileResult:
    module_prefix = _module_prefix_for(path, project_root)
    try:
        analysis = analyze_file(path)
    except OSError as exc:
        return ContractizeFileResult(
            path=path,
            module_prefix=module_prefix,
            file_cpc=None,
            section_cpcs={},
            errors=[f"unreadable: {exc}"],
        )

    if analysis.parse_error:
        return ContractizeFileResult(
            path=path,
            module_prefix=module_prefix,
            file_cpc=None,
            section_cpcs={},
            errors=[analysis.parse_error],
        )

    file_cpc = (
        None
        if analysis.file_has_existing_cpc
        else draft_file_cpc(
            analysis,
            module_prefix=module_prefix,
            super_cohort=config.super_cohort,
            cohort=config.default_cohort,
        )
    )
    section_cpcs = {
        section_key(section): draft_cpc_for_section(
            section,
            module_prefix=module_prefix,
            super_cohort=config.super_cohort,
            cohort=config.default_cohort,
        )
        for section in analysis.sections
        if not section.has_existing_cpc
    }
    result = ContractizeFileResult(
        path=path,
        module_prefix=module_prefix,
        file_cpc=file_cpc,
        section_cpcs=section_cpcs,
        warnings=list(analysis.warnings),
    )
    if config.mode == "annotate":
        _maybe_annotate(path, analysis, result, config)
    return result


def _maybe_annotate(
    path: Path,
    analysis: FileAnalysis,
    result: ContractizeFileResult,
    config: ContractizeConfig,
) -> None:
    original = path.read_text(encoding="utf-8")
    annotated = inject_cpcs_into_source(
        original, analysis, result.file_cpc, result.section_cpcs
    )
    ok, err = compile_ok(annotated, filename=str(path))
    result.compile_ok = ok
    if not ok:
        result.errors.append(err)
        return
    if not ast_equivalent(original, annotated):
        result.ast_preserved = False
        result.errors.append("AST changed after annotation; output discarded.")
        return
    relative = _relative_to(path, config.source)
    out_path = config.output / "annotated" / relative
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(annotated, encoding="utf-8")
    result.annotated_path = out_path


def _collect_python_files(source: Path) -> list[Path]:
    if source.is_file():
        return [source]
    skip = {"__pycache__", ".git", ".venv", "venv", "build", "dist", "node_modules"}
    return sorted(
        p
        for p in source.rglob("*.py")
        if not any(part in skip for part in p.parts)
    )


def _project_root(config: ContractizeConfig) -> Path:
    if config.project_root:
        return config.project_root
    return config.source.parent if config.source.is_file() else config.source


def _module_prefix_for(path: Path, project_root: Path) -> str:
    try:
        rel = path.resolve().relative_to(project_root.resolve())
    except ValueError:
        rel = Path(path.name)
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return path.stem
    return ".".join(parts)


def _relative_to(path: Path, source: Path) -> Path:
    source = source.resolve()
    try:
        if source.is_file():
            return Path(path.name)
        return path.resolve().relative_to(source)
    except ValueError:
        return Path(path.name)


