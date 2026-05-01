"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize.injector             ║
# ║ purpose:      Insert formatted CPC comment blocks into       ║
# ║               source text immediately before each function,  ║
# ║               async function, class, or method definition.   ║
# ║               Indentation is preserved; decorators are kept  ║
# ║               together with their targets.                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source: str (original file contents)                     ║
# ║   - analysis: FileAnalysis describing sections               ║
# ║   - file_cpc: dict | None for the file-level CPC             ║
# ║   - section_cpcs: dict keyed by section key                  ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - str: annotated source                                    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not modify executable behavior (AST-preserving)     ║
# ║   - Must place CPCs above decorators, not between them       ║
# ║   - Must respect shebang and encoding declarations           ║
# ║   - Must skip sections that already have a CPC               ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - The output still parses via ast.parse                    ║
# ║   - Original trailing newline is preserved                   ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not inject CPCs as docstrings                         ║
# ║   - Do not alter the AST                                     ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] correct placement at every insert site        ║
# ║   - [robustness] handle nested and decorated definitions     ║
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

from typing import Any

from code_covenant.contractize.sections import CodeSection, FileAnalysis
from code_covenant.contracts.formatter import format_cpc_python


def section_key(section: CodeSection) -> str:
    """Composite key used to look up a section's draft CPC."""
    if section.parent_class:
        return f"{section.parent_class}.{section.name}"
    return section.name


def inject_cpcs_into_source(
    source: str,
    analysis: FileAnalysis,
    file_cpc: dict[str, Any] | None,
    section_cpcs: dict[str, dict[str, Any]],
) -> str:
    """Return an annotated version of source with CPCs inserted at each section."""
    trailing_newline = source.endswith("\n")
    lines = source.splitlines()

    sorted_pairs = _pairs_in_reverse(analysis, section_cpcs)
    for section, cpc in sorted_pairs:
        if section.has_existing_cpc:
            continue
        cpc_text = _indent_block(format_cpc_python(cpc), section.indent)
        insert_at = max(section.insert_line - 1, 0)
        lines.insert(insert_at, "")
        lines.insert(insert_at, cpc_text)

    if file_cpc and not analysis.file_has_existing_cpc:
        lines = _insert_file_cpc(lines, file_cpc)

    joined = "\n".join(lines)
    if trailing_newline and not joined.endswith("\n"):
        joined += "\n"
    return joined


def _pairs_in_reverse(
    analysis: FileAnalysis, section_cpcs: dict[str, dict[str, Any]]
) -> list[tuple[CodeSection, dict[str, Any]]]:
    pairs: list[tuple[CodeSection, dict[str, Any]]] = []
    for section in analysis.sections:
        key = section_key(section)
        cpc = section_cpcs.get(key)
        if cpc is None:
            continue
        pairs.append((section, cpc))
    pairs.sort(key=lambda pair: pair[0].insert_line, reverse=True)
    return pairs


def _indent_block(text: str, indent: int) -> str:
    if indent <= 0:
        return text
    prefix = " " * indent
    return "\n".join(prefix + line if line else line for line in text.splitlines())


def _insert_file_cpc(lines: list[str], file_cpc: dict[str, Any]) -> list[str]:
    """Insert a file-level CPC at the correct position (after shebang and encoding)."""
    insert_at = _find_file_cpc_insert_line(lines)
    cpc_text = format_cpc_python(file_cpc)
    lines = list(lines)
    lines.insert(insert_at, "")
    lines.insert(insert_at, cpc_text)
    return lines


def _find_file_cpc_insert_line(lines: list[str]) -> int:
    i = 0
    if i < len(lines) and lines[i].startswith("#!"):
        i += 1
    if i < len(lines):
        stripped = lines[i].strip()
        if stripped.startswith("#") and ("coding" in stripped or "encoding" in stripped):
            i += 1
    return i
