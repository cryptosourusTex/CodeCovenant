"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.decanter.scanner                 ║
# ║ purpose:      Walk a source tree, run the contractize        ║
# ║               analyzer on each file, combine its side-effect ║
# ║               flags with zone signals, and classify every    ║
# ║               section into a HookCandidate with a 0–6 level. ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source_root: Path                                        ║
# ║   - excludes: iterable of path fragments to skip             ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[HookCandidate]                                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Prohibited sections always map to level 0                ║
# ║   - Destructive sections always map to level 6               ║
# ║   - Order is deterministic                                   ║
# ║   - Must tolerate unreadable or unparseable files            ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every candidate has a hook_level in 0..6                 ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files                                       ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not downgrade the classification for prohibited zones ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] conservative classification                 ║
# ║   - [clarity] explicit reasoning list per candidate          ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       decanter                                       ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from code_covenant.contractize.analyzer import analyze_file
from code_covenant.contractize.sections import CodeSection, FileAnalysis
from code_covenant.contracts.parser import parse_first_cpc
from code_covenant.decanter.levels import (
    EXTERNAL_OR_DESTRUCTIVE_LEVEL,
    LOCAL_READ_LEVEL,
    LOCAL_WRITE_LEVEL,
    NETWORK_READ_LEVEL,
    OBSERVABLE_LEVEL,
    PROHIBITED_LEVEL,
    PURE_LEVEL,
    PASSIVE_HOOK_SAFE_LEVELS,
    HOOK_LEVEL_NAMES,
    level_name,
)
from code_covenant.decanter.zones import ZoneSignals, detect_zone_signals

_DEFAULT_EXCLUDES: tuple[str, ...] = (
    ".git", ".venv", "venv", "__pycache__", "build", "dist",
    "node_modules", ".pytest_cache", ".ruff_cache",
    "cpc_bad", "invalid",
)


@dataclass
class HookCandidate:
    """One section's agent-readiness classification."""

    module: str
    file_path: Path
    section_name: str
    section_kind: str
    hook_level: int
    hook_level_name: str
    reasoning: list[str] = field(default_factory=list)
    prohibited: bool = False
    prohibited_reasons: list[str] = field(default_factory=list)
    destructive: bool = False
    destructive_reasons: list[str] = field(default_factory=list)
    writes: bool = False
    write_reasons: list[str] = field(default_factory=list)
    reads: bool = False
    has_io: bool = False
    has_network: bool = False
    has_filesystem: bool = False
    passive_hook_safe: bool = False
    tool_surface_candidate: bool = False


def scan_source(
    source_root: Path,
    *,
    excludes: Iterable[str] | None = None,
) -> list[HookCandidate]:
    """Walk source_root and return a classified HookCandidate for each section."""
    excluded = tuple(_DEFAULT_EXCLUDES) + tuple(excludes or ())
    results: list[HookCandidate] = []
    for path in sorted(source_root.rglob("*.py")):
        if any(part in excluded for part in path.parts):
            continue
        try:
            analysis = analyze_file(path)
        except (OSError, UnicodeDecodeError):
            continue
        if analysis.parse_error:
            continue
        file_cpc = _file_cpc(path)
        for section in analysis.sections:
            candidate = _classify_section(section, analysis, file_cpc, path)
            results.append(candidate)
    return results


def _file_cpc(path: Path) -> dict[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    return parse_first_cpc(text)


def _classify_section(
    section: CodeSection,
    analysis: FileAnalysis,
    file_cpc: dict[str, Any] | None,
    path: Path,
) -> HookCandidate:
    signals = detect_zone_signals(
        name=_qualified_name(section),
        source_text=_section_source(section, path),
        file_imports=_file_imports(path),
        cpc=file_cpc,
    )
    level, reasoning = _assign_level(section, signals)
    module = _module_name(file_cpc, section, path)
    return HookCandidate(
        module=module,
        file_path=path,
        section_name=section.name,
        section_kind=section.kind,
        hook_level=level,
        hook_level_name=level_name(level),
        reasoning=reasoning,
        prohibited=signals.prohibited,
        prohibited_reasons=list(signals.prohibited_reasons),
        destructive=signals.destructive,
        destructive_reasons=list(signals.destructive_reasons),
        writes=signals.writes,
        write_reasons=list(signals.write_reasons),
        reads=signals.reads,
        has_io=section.has_io,
        has_network=section.has_network,
        has_filesystem=section.has_filesystem,
        passive_hook_safe=level in PASSIVE_HOOK_SAFE_LEVELS and not signals.prohibited,
        tool_surface_candidate=_is_tool_surface(level, section, signals),
    )


def _file_imports(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    lines: list[str] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("import ") or stripped.startswith("from "):
            lines.append(stripped)
    return lines


def _section_source(section: CodeSection, path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    lines = text.splitlines()
    if section.start_line < 1 or section.end_line > len(lines):
        return ""
    return "\n".join(lines[section.start_line - 1 : section.end_line])


def _assign_level(
    section: CodeSection, signals: ZoneSignals
) -> tuple[int, list[str]]:
    reasoning: list[str] = []
    if signals.prohibited:
        reasoning.extend(signals.prohibited_reasons)
        return PROHIBITED_LEVEL, reasoning
    if signals.destructive:
        reasoning.extend(signals.destructive_reasons)
        return EXTERNAL_OR_DESTRUCTIVE_LEVEL, reasoning
    if section.has_network and signals.writes:
        reasoning.append("network + write method call")
        return EXTERNAL_OR_DESTRUCTIVE_LEVEL, reasoning
    if section.has_filesystem and signals.writes:
        reasoning.append("filesystem + write method call")
        return LOCAL_WRITE_LEVEL, reasoning
    if section.has_network:
        reasoning.append("non-mutating network call detected")
        return NETWORK_READ_LEVEL, reasoning
    if section.has_filesystem:
        reasoning.append("filesystem access without explicit write method")
        return LOCAL_READ_LEVEL, reasoning
    if section.has_io:
        reasoning.append("process I/O (print/logging) detected")
        return OBSERVABLE_LEVEL, reasoning
    reasoning.append("no side effects detected")
    return PURE_LEVEL, reasoning


def _is_tool_surface(
    level: int, section: CodeSection, signals: ZoneSignals
) -> bool:
    if signals.prohibited or level == PROHIBITED_LEVEL:
        return False
    if section.kind not in ("function", "async_function"):
        return False
    if section.name.startswith("_"):
        return False
    return level <= NETWORK_READ_LEVEL


def _qualified_name(section: CodeSection) -> str:
    if section.parent_class:
        return f"{section.parent_class}.{section.name}"
    return section.name


def _module_name(
    file_cpc: dict[str, Any] | None, section: CodeSection, path: Path
) -> str:
    if file_cpc and isinstance(file_cpc.get("module"), str):
        base = str(file_cpc["module"]).strip()
    else:
        base = path.stem
    qualified = _qualified_name(section)
    return f"{base}.{qualified}" if qualified else base


def hook_candidate_to_dict(candidate: HookCandidate) -> dict[str, Any]:
    """Serialise a HookCandidate for JSON export."""
    return {
        "module": candidate.module,
        "file": str(candidate.file_path),
        "section_name": candidate.section_name,
        "section_kind": candidate.section_kind,
        "hook_level": candidate.hook_level,
        "hook_level_name": candidate.hook_level_name,
        "reasoning": list(candidate.reasoning),
        "prohibited": candidate.prohibited,
        "prohibited_reasons": list(candidate.prohibited_reasons),
        "destructive": candidate.destructive,
        "destructive_reasons": list(candidate.destructive_reasons),
        "writes": candidate.writes,
        "write_reasons": list(candidate.write_reasons),
        "reads": candidate.reads,
        "has_io": candidate.has_io,
        "has_network": candidate.has_network,
        "has_filesystem": candidate.has_filesystem,
        "passive_hook_safe": candidate.passive_hook_safe,
        "tool_surface_candidate": candidate.tool_surface_candidate,
    }


def level_name_map() -> dict[int, str]:
    """Return a copy of the level-name map for callers that render summaries."""
    return dict(HOOK_LEVEL_NAMES)
