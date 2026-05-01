"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize.sections             ║
# ║ purpose:      Define the CodeSection and FileAnalysis        ║
# ║               dataclasses that carry structural information  ║
# ║               about a file from the analyzer to the drafter  ║
# ║               and injector.                                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - AST-derived field values from the analyzer               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - CodeSection records                                      ║
# ║   - FileAnalysis records                                     ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Fields must be simple, serialisable types                ║
# ║   - Instances must be hashable-per-id (dataclass default)    ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - start_line and end_line are 1-based                      ║
# ║   - line_count equals end_line - start_line + 1              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not break __post_init__ line_count computation        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the record small and obvious              ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contractize                                    ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CodeSection:
    """A discrete top-level or class-level section of Python source."""

    name: str
    kind: str
    start_line: int
    end_line: int
    insert_line: int
    indent: int = 0
    params: list[dict[str, str]] = field(default_factory=list)
    returns: str = ""
    decorators: list[str] = field(default_factory=list)
    docstring: str = ""
    parent_class: str = ""
    has_io: bool = False
    has_network: bool = False
    has_filesystem: bool = False
    asserts: list[str] = field(default_factory=list)
    line_count: int = 0
    has_existing_cpc: bool = False

    def __post_init__(self) -> None:
        self.line_count = self.end_line - self.start_line + 1


@dataclass
class FileAnalysis:
    """Everything the drafter needs about a file to emit CPCs."""

    file_path: str
    total_lines: int
    sections: list[CodeSection] = field(default_factory=list)
    file_docstring: str = ""
    file_has_existing_cpc: bool = False
    warnings: list[str] = field(default_factory=list)
    parse_error: str = ""
