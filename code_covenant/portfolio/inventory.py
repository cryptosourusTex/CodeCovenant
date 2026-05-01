"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.inventory              ║
# ║ purpose:      Discover the file-level CPC targets available  ║
# ║               in a project. Walks a source tree, parses the  ║
# ║               first CPC block in every .py file, and yields  ║
# ║               TargetRecord rows ready for scheduling.        ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source_root: Path                                        ║
# ║   - excludes: iterable of path fragments to skip             ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[TargetRecord]                                       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must skip files without a parseable CPC                  ║
# ║   - Must return targets in deterministic order               ║
# ║   - Must not raise on unreadable files (log and skip)        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every TargetRecord has a file_path that exists           ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads source files                                       ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not modify source files during discovery              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] tolerate malformed sources                  ║
# ║   - [clarity] simple, deterministic ordering                 ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from code_covenant.contracts.parser import parse_first_cpc

_DEFAULT_EXCLUDES: tuple[str, ...] = (
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    ".pytest_cache",
    ".ruff_cache",
    "cpc_bad",
    "invalid",
    "tests",
)


@dataclass
class TargetRecord:
    """One file-level target the portfolio runner may attempt."""

    module: str
    file_path: Path
    cpc: dict[str, Any]
    attempts: int = 0
    merges: int = 0
    rejects: int = 0
    reviews: int = 0
    last_decision: str | None = None
    last_attempt_at: float | None = None
    last_reason: str = ""
    last_proposal_id: str | None = None
    failure_dimensions: list[str] = field(default_factory=list)


def load_targets(
    source_root: Path,
    *,
    excludes: Iterable[str] | None = None,
) -> list[TargetRecord]:
    """Scan source_root for .py files and return one TargetRecord per file CPC."""
    excluded = tuple(_DEFAULT_EXCLUDES) + tuple(excludes or ())
    targets: list[TargetRecord] = []
    for path in sorted(source_root.rglob("*.py")):
        if any(part in excluded for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        cpc = parse_first_cpc(text)
        if not cpc or not cpc.get("module"):
            continue
        targets.append(
            TargetRecord(
                module=str(cpc["module"]).strip(),
                file_path=path,
                cpc=cpc,
            )
        )
    return targets
