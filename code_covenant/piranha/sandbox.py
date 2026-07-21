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
# ║   - Existing roots require the exact Piranha owner marker    ║
# ║   - Source entries must be regular files or directories      ║
# ║   - Must refuse to run if the source looks like the repo     ║
# ║     root (presence of .git) unless explicitly allowed        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - SandboxLayout.src is a child of SandboxLayout.root       ║
# ║   - All helper paths validate via validate_contained         ║
# ║   - A materialised root carries the Piranha owner marker     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Creates the sandbox tree on disk                         ║
# ║   - Copies source files                                      ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not follow symlinks when copying                      ║
# ║   - Do not return layouts whose paths escape sandbox_root    ║
# ║   - Do not delete an existing unowned root                   ║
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

import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path


_OWNERSHIP_MARKER = ".piranha-owned-v1"
_OWNERSHIP_MARKER_CONTENT = "code-covenant:piranha-sandbox:v1\n"
_NOISE_NAMES = frozenset({".git", "__pycache__", ".venv", "venv", ".pytest_cache", "node_modules"})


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
    source_input = config.source_root.expanduser().absolute()
    root_input = config.sandbox_root.expanduser().absolute()
    if source_input.is_symlink():
        raise SandboxError(f"source_root must not be a symlink: {source_input}")
    if root_input.is_symlink():
        raise SandboxError(f"sandbox_root must not be a symlink: {root_input}")
    source = source_input.resolve()
    root = root_input.resolve()
    _validate_roots(source, root, allow_repo_root=config.allow_repo_root)
    _validate_source_tree(source)
    _prepare_owned_root(root)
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
        raise SandboxError(f"path {resolved} escapes sandbox root {root_resolved}") from exc


def _validate_roots(source: Path, sandbox: Path, *, allow_repo_root: bool) -> None:
    if not source.exists() or not source.is_dir():
        raise SandboxError(f"source is not a directory: {source}")
    if sandbox == source:
        raise SandboxError("sandbox_root must differ from source_root")
    if _is_ancestor(source, sandbox):
        raise SandboxError(f"sandbox_root {sandbox} is inside source {source}")
    if _is_ancestor(sandbox, source):
        raise SandboxError(f"source {source} is inside sandbox_root {sandbox}")
    _reject_dangerous_root(sandbox)
    git_marker = source / ".git"
    if not allow_repo_root and (git_marker.exists() or git_marker.is_symlink()):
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
    # Preserve (rather than follow) a link introduced by a source-tree race, then
    # reject it in the copied tree.  ``symlinks=False`` would dereference it and
    # could copy data from outside source_root.
    shutil.copytree(source, destination, symlinks=True, ignore=_ignore_noise)
    _validate_source_tree(destination)


def _ignore_noise(directory: str, names: list[str]) -> list[str]:
    return [name for name in names if name in _NOISE_NAMES]


def _prepare_owned_root(root: Path) -> None:
    """Create root, destructively refreshing it only when Piranha owns it."""
    if root.exists():
        if not root.is_dir():
            raise SandboxError(f"sandbox_root is not a directory: {root}")
        marker = root / _OWNERSHIP_MARKER
        if marker.is_symlink() or not marker.is_file():
            raise SandboxError(f"refusing to replace existing unowned sandbox_root: {root}")
        try:
            marker_content = marker.read_text(encoding="utf-8")
        except OSError as exc:
            raise SandboxError(f"cannot verify sandbox ownership marker: {marker}") from exc
        if marker_content != _OWNERSHIP_MARKER_CONTENT:
            raise SandboxError(f"refusing sandbox_root with invalid ownership marker: {root}")
        _make_owned_tree_removable(root)
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=False)
    (root / _OWNERSHIP_MARKER).write_text(_OWNERSHIP_MARKER_CONTENT, encoding="utf-8")


def _make_owned_tree_removable(root: Path) -> None:
    """Restore owner access to directories in a verified Piranha-owned tree."""
    pending = [root]
    while pending:
        directory = pending.pop()
        try:
            directory.chmod(stat.S_IRWXU)
            entries = list(os.scandir(directory))
        except OSError as exc:
            raise SandboxError(f"cannot prepare owned sandbox for refresh: {directory}") from exc
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    pending.append(Path(entry.path))
            except OSError as exc:
                raise SandboxError(f"cannot inspect owned sandbox entry: {entry.path}") from exc


def _reject_dangerous_root(root: Path) -> None:
    protected = {
        Path(root.anchor).resolve(),
        Path.home().resolve(),
        Path.cwd().resolve(),
        Path(tempfile.gettempdir()).resolve(),
        Path("/tmp").resolve(),
        Path("/var/tmp").resolve(),
        Path("/private/tmp").resolve(),
    }
    for protected_root in protected:
        if root == protected_root or _is_ancestor(root, protected_root):
            raise SandboxError(f"refusing dangerous sandbox_root: {root}")


def _validate_source_tree(source: Path) -> None:
    """Accept only real directories and regular files in the copied tree."""
    pending = [source]
    while pending:
        directory = pending.pop()
        try:
            entries = list(os.scandir(directory))
        except OSError as exc:
            raise SandboxError(f"cannot inspect source directory: {directory}") from exc
        for entry in entries:
            path = Path(entry.path)
            try:
                mode = entry.stat(follow_symlinks=False).st_mode
            except OSError as exc:
                raise SandboxError(f"cannot inspect source entry: {path}") from exc
            if stat.S_ISLNK(mode):
                raise SandboxError(f"source contains symlink: {path}")
            if stat.S_ISDIR(mode):
                if entry.name not in _NOISE_NAMES:
                    pending.append(path)
                continue
            if not stat.S_ISREG(mode):
                raise SandboxError(f"source contains special file: {path}")
