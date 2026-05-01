"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha.sandbox                  ║
# ║ purpose:      Materialise an isolated workspace for a lab    ║
# ║               run, and enforce path containment: every path  ║
# ║               the lab writes to must descend from the        ║
# ║               sandbox root. Never touches the host source.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - SandboxConfig: source + sandbox_root + optional          ║
# ║     sub-directory layout                                     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - SandboxLayout with absolute paths to src, proposals,     ║
# ║     ledger, engine workdirs, and report                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - sandbox_root must not overlap source                     ║
# ║   - Every lab output path must be inside sandbox_root        ║
# ║   - materialize_sandbox must copy files only; no symlinks    ║
# ║   - Must refuse to run if the source looks like the repo     ║
# ║     root (presence of .git) unless explicitly allowed        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - SandboxLayout.src is a child of SandboxLayout.root       ║
# ║   - All helper paths validate via validate_contained         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Creates the sandbox tree on disk                         ║
# ║   - Copies source files                                      ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not follow symlinks when copying                      ║
# ║   - Do not return layouts whose paths escape sandbox_root    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] strict path containment                     ║
# ║   - [clarity] obvious layout shape                           ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path


class SandboxError(RuntimeError):
    """Raised when a Piranha Lab operation would escape the sandbox."""


@dataclass
class SandboxConfig:
    """Inputs for sandbox materialisation."""

    source_root: Path
    sandbox_root: Path
    allow_repo_root: bool = False


@dataclass
class SandboxLayout:
    """All absolute paths a lab run will write to."""

    root: Path
    src: Path
    proposals_dir: Path
    ledger_path: Path
    workdir_root: Path
    report_path: Path
    lab_state_path: Path
    benchmark_history_path: Path


def materialize_sandbox(config: SandboxConfig) -> SandboxLayout:
    """Create an isolated sandbox copy of source_root and return its layout."""
    source = config.source_root.resolve()
    root = config.sandbox_root.resolve()
    _validate_roots(source, root, allow_repo_root=config.allow_repo_root)
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)
    layout = _build_layout(root)
    _copy_source(source, layout.src)
    layout.proposals_dir.mkdir(parents=True, exist_ok=True)
    layout.workdir_root.mkdir(parents=True, exist_ok=True)
    return layout


def validate_contained(path: Path, sandbox_root: Path) -> None:
    """Raise SandboxError if path does not resolve under sandbox_root."""
    resolved = path.resolve()
    root_resolved = sandbox_root.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise SandboxError(
            f"path {resolved} escapes sandbox root {root_resolved}"
        ) from exc


def _validate_roots(
    source: Path, sandbox: Path, *, allow_repo_root: bool
) -> None:
    if not source.exists() or not source.is_dir():
        raise SandboxError(f"source is not a directory: {source}")
    if sandbox == source:
        raise SandboxError("sandbox_root must differ from source_root")
    if _is_ancestor(source, sandbox):
        raise SandboxError(
            f"sandbox_root {sandbox} is inside source {source}"
        )
    if _is_ancestor(sandbox, source):
        raise SandboxError(
            f"source {source} is inside sandbox_root {sandbox}"
        )
    if not allow_repo_root and (source / ".git").is_dir():
        raise SandboxError(
            "source appears to be a git repo root; pass allow_repo_root=True "
            "to confirm you really want to materialise it."
        )


def _is_ancestor(outer: Path, inner: Path) -> bool:
    try:
        inner.resolve().relative_to(outer.resolve())
    except ValueError:
        return False
    return True


def _build_layout(root: Path) -> SandboxLayout:
    return SandboxLayout(
        root=root,
        src=root / "src",
        proposals_dir=root / "proposals",
        ledger_path=root / "ledger.jsonl",
        workdir_root=root / "engine_workdirs",
        report_path=root / "piranha_lab_report.md",
        lab_state_path=root / "piranha_state.json",
        benchmark_history_path=root / "benchmark_history.tsv",
    )


def _copy_source(source: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, symlinks=False, ignore=_ignore_noise)


def _ignore_noise(directory: str, names: list[str]) -> list[str]:
    skip = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", "node_modules"}
    return [name for name in names if name in skip]
