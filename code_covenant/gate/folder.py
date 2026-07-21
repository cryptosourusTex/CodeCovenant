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
# ║   - Module and proposal id must be safe single path names    ║
# ║   - Proposal paths must stay under a real proposals_dir      ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - The returned path exists and contains the seven files    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes files under proposals_dir                         ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not permit overwriting an existing proposal           ║
# ║   - Do not follow proposal or artifact symlinks              ║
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
import re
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
_MODULE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*")
_PROPOSAL_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def build_proposal_folder(proposals_dir: Path, module: str, proposal_id: str) -> Path:
    """Create the per-proposal directory path and return it. Raises on conflict."""
    _validate_module(module)
    _validate_proposal_id(proposal_id)

    raw_base = proposals_dir.expanduser().absolute()
    if raw_base.is_symlink():
        raise ValueError(f"proposals_dir must not be a symlink: {raw_base}")
    raw_base.mkdir(parents=True, exist_ok=True)
    if raw_base.is_symlink() or not raw_base.is_dir():
        raise NotADirectoryError(f"proposals_dir is not a real directory: {raw_base}")
    base = raw_base.resolve()

    module_dir = base / module
    _validate_contained(module_dir, base)
    if module_dir.is_symlink():
        raise ValueError(f"proposal module directory must not be a symlink: {module_dir}")
    if module_dir.exists() and not module_dir.is_dir():
        raise NotADirectoryError(f"proposal module path is not a directory: {module_dir}")
    module_dir.mkdir(exist_ok=True)
    _validate_real_contained_directory(module_dir, base)

    folder = module_dir / proposal_id
    _validate_contained(folder, base)
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(f"proposal folder already exists: {folder}")
    folder.mkdir(exist_ok=False)
    _validate_real_contained_directory(folder, base)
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
    raw_folder = folder.expanduser().absolute()
    if raw_folder.is_symlink() or raw_folder.resolve() != raw_folder:
        raise ValueError(f"proposal folder must not traverse symlinks: {raw_folder}")
    if not raw_folder.is_dir():
        raise NotADirectoryError(f"proposal folder is not a directory: {raw_folder}")
    _write_new_text(raw_folder / "before.py", before_source)
    _write_new_text(raw_folder / "after.py", after_source)
    _write_new_text(raw_folder / "diff.patch", diff_text)
    _write_new_text(
        raw_folder / "metrics.json",
        json.dumps(metrics, indent=2, sort_keys=True) + "\n",
    )
    _write_new_text(
        raw_folder / "constraint_grade.json",
        json.dumps(constraint_grade, indent=2, sort_keys=True) + "\n",
    )
    _write_new_text(
        raw_folder / "decision.json",
        json.dumps(decision, indent=2, sort_keys=True) + "\n",
    )
    _write_new_text(raw_folder / "rationale.md", rationale or "(no rationale supplied)\n")


def required_artifact_files() -> tuple[str, ...]:
    """Return the tuple of filenames every proposal folder is expected to hold."""
    return _ARTIFACT_FILES


def existing_proposal_folder(proposals_dir: Path, module: str, proposal_id: str) -> Path:
    """Resolve an existing folder without permitting traversal or symlinks."""
    _validate_module(module)
    _validate_proposal_id(proposal_id)
    raw_base = proposals_dir.expanduser().absolute()
    if raw_base.is_symlink():
        raise ValueError(f"proposals_dir is not a real directory: {raw_base}")
    if not raw_base.exists():
        raise FileNotFoundError(f"proposals_dir does not exist: {raw_base}")
    if not raw_base.is_dir():
        raise NotADirectoryError(f"proposals_dir is not a directory: {raw_base}")
    base = raw_base.resolve()
    folder = base / module / proposal_id
    _validate_contained(folder, base)
    _validate_real_contained_directory(folder, base)
    return folder


def _validate_module(module: str) -> None:
    if not isinstance(module, str) or len(module) > 255 or not _MODULE_RE.fullmatch(module):
        raise ValueError(f"invalid CPC module for proposal folder: {module!r}")


def _validate_proposal_id(proposal_id: str) -> None:
    if (
        not isinstance(proposal_id, str)
        or not _PROPOSAL_ID_RE.fullmatch(proposal_id)
        or proposal_id in {".", ".."}
    ):
        raise ValueError(f"invalid proposal_id for proposal folder: {proposal_id!r}")


def _validate_contained(path: Path, root: Path) -> None:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"proposal path escapes proposals_dir: {path}") from exc


def _validate_real_contained_directory(path: Path, root: Path) -> None:
    if path.is_symlink():
        raise ValueError(f"proposal path is not a real directory: {path}")
    if not path.exists():
        raise FileNotFoundError(f"proposal path does not exist: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"proposal path is not a directory: {path}")
    resolved = path.resolve()
    _validate_contained(resolved, root)
    if resolved != path:
        raise ValueError(f"proposal path traverses a symlink: {path}")


def _write_new_text(path: Path, content: str) -> None:
    # Exclusive creation prevents a pre-planted artifact symlink from being
    # followed and also preserves the no-overwrite proposal invariant.
    with path.open("x", encoding="utf-8") as stream:
        stream.write(content)
