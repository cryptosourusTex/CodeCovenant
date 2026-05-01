"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.folder                      ║
# ║ purpose:      Create and populate the on-disk proposal       ║
# ║               folder for a single evaluation run. Writes     ║
# ║               before.py, after.py, diff.patch, metrics.json, ║
# ║               constraint_grade.json, decision.json, and      ║
# ║               rationale.md under a timestamped directory.    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - proposals_dir: Path                                      ║
# ║   - module: str (dotted module path)                         ║
# ║   - proposal_id: str (timestamp or provided id)              ║
# ║   - artifact payload dicts and strings                       ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Path to the populated proposal folder                    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must create all parent directories                       ║
# ║   - Must not overwrite an existing proposal folder           ║
# ║   - Must write JSON with stable key ordering                 ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - The returned path exists and contains the seven files    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes files under proposals_dir                         ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not permit overwriting an existing proposal           ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] obvious, stable on-disk layout                 ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_ARTIFACT_FILES: tuple[str, ...] = (
    "before.py",
    "after.py",
    "diff.patch",
    "metrics.json",
    "constraint_grade.json",
    "decision.json",
    "rationale.md",
)


def build_proposal_folder(
    proposals_dir: Path, module: str, proposal_id: str
) -> Path:
    """Create the per-proposal directory path and return it. Raises on conflict."""
    safe_module = module or "unknown_module"
    folder = proposals_dir / safe_module / proposal_id
    if folder.exists():
        raise FileExistsError(f"proposal folder already exists: {folder}")
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def write_proposal_artifacts(
    folder: Path,
    *,
    before_source: str,
    after_source: str,
    diff_text: str,
    metrics: dict[str, Any],
    constraint_grade: list[dict[str, Any]],
    decision: dict[str, Any],
    rationale: str,
) -> None:
    """Write every standard proposal artifact into folder."""
    (folder / "before.py").write_text(before_source, encoding="utf-8")
    (folder / "after.py").write_text(after_source, encoding="utf-8")
    (folder / "diff.patch").write_text(diff_text, encoding="utf-8")
    (folder / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (folder / "constraint_grade.json").write_text(
        json.dumps(constraint_grade, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (folder / "decision.json").write_text(
        json.dumps(decision, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (folder / "rationale.md").write_text(rationale or "(no rationale supplied)\n",
                                         encoding="utf-8")


def required_artifact_files() -> tuple[str, ...]:
    """Return the tuple of filenames every proposal folder is expected to hold."""
    return _ARTIFACT_FILES
