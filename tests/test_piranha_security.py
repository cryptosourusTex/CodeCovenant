"""Focused fail-closed path tests for Piranha's mutation boundaries."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from code_covenant.gate.folder import (
    build_proposal_folder,
    write_proposal_artifacts,
)
from code_covenant.gate.pipeline import rollback_proposal
from code_covenant.piranha.sandbox import (
    SandboxConfig,
    SandboxError,
    materialize_sandbox,
)
from code_covenant.piranha.execution import (
    ConfinementError,
    _cleanup_completion_receipt,
    _prepare_completion_receipt,
    _read_roots,
    _sanitized_env,
    _tree_usage,
    _verify_completion_receipt,
    require_confinement_backend,
)


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    source.mkdir()
    (source / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    return source


def test_existing_unowned_sandbox_is_refused_without_deleting_it(tmp_path: Path):
    source = _source(tmp_path)
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    sentinel = sandbox / "keep.txt"
    sentinel.write_text("not Piranha's", encoding="utf-8")

    with pytest.raises(SandboxError, match="unowned"):
        materialize_sandbox(SandboxConfig(source, sandbox))

    assert sentinel.read_text(encoding="utf-8") == "not Piranha's"


def test_owned_sandbox_can_be_safely_refreshed(tmp_path: Path):
    source = _source(tmp_path)
    sandbox = tmp_path / "sandbox"
    first = materialize_sandbox(SandboxConfig(source, sandbox))
    stale = first.root / "stale.txt"
    stale.write_text("remove me", encoding="utf-8")

    second = materialize_sandbox(SandboxConfig(source, sandbox))

    assert not stale.exists()
    assert (second.src / "module.py").is_file()


def test_owned_sandbox_refresh_handles_read_only_control_artifacts(tmp_path: Path):
    source = _source(tmp_path)
    sandbox = tmp_path / "sandbox"
    first = materialize_sandbox(SandboxConfig(source, sandbox))
    control = first.root / ".piranha-control-stale"
    control.mkdir()
    (control / "runner.py").write_text("stale", encoding="utf-8")
    control.chmod(0o500)

    second = materialize_sandbox(SandboxConfig(source, sandbox))

    assert not control.exists()
    assert (second.src / "module.py").is_file()


def test_invalid_ownership_marker_is_refused_without_deleting_root(tmp_path: Path):
    source = _source(tmp_path)
    sandbox = tmp_path / "sandbox"
    layout = materialize_sandbox(SandboxConfig(source, sandbox))
    marker = layout.root / ".piranha-owned-v1"
    marker.write_text("not-the-owner-token\n", encoding="utf-8")
    sentinel = layout.root / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")

    with pytest.raises(SandboxError, match="invalid ownership marker"):
        materialize_sandbox(SandboxConfig(source, sandbox))

    assert sentinel.read_text(encoding="utf-8") == "keep"


def test_sandbox_root_symlink_is_refused(tmp_path: Path):
    source = _source(tmp_path)
    target = tmp_path / "target"
    target.mkdir()
    sandbox_link = tmp_path / "sandbox-link"
    sandbox_link.symlink_to(target, target_is_directory=True)

    with pytest.raises(SandboxError, match="must not be a symlink"):
        materialize_sandbox(SandboxConfig(source, sandbox_link))


def test_dangerous_sandbox_root_is_refused_before_deletion(tmp_path: Path):
    source = _source(tmp_path)
    with pytest.raises(SandboxError, match="dangerous sandbox_root"):
        materialize_sandbox(SandboxConfig(source, Path.home()))


def test_source_root_symlink_is_refused(tmp_path: Path):
    source = _source(tmp_path)
    source_link = tmp_path / "source-link"
    source_link.symlink_to(source, target_is_directory=True)

    with pytest.raises(SandboxError, match="source_root must not be a symlink"):
        materialize_sandbox(SandboxConfig(source_link, tmp_path / "sandbox"))


def test_source_tree_symlink_is_refused_instead_of_followed(tmp_path: Path):
    source = _source(tmp_path)
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    (source / "linked.py").symlink_to(outside)

    with pytest.raises(SandboxError, match="source contains symlink"):
        materialize_sandbox(SandboxConfig(source, tmp_path / "sandbox"))


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFO unsupported")
def test_source_tree_special_file_is_refused(tmp_path: Path):
    source = _source(tmp_path)
    os.mkfifo(source / "commands.fifo")

    with pytest.raises(SandboxError, match="source contains special file"):
        materialize_sandbox(SandboxConfig(source, tmp_path / "sandbox"))


def test_git_file_marks_repo_root_and_is_ignored_when_allowed(tmp_path: Path):
    source = _source(tmp_path)
    (source / ".git").write_text("gitdir: ../actual.git\n", encoding="utf-8")

    with pytest.raises(SandboxError, match="git repo root"):
        materialize_sandbox(SandboxConfig(source, tmp_path / "sandbox-refused"))

    layout = materialize_sandbox(
        SandboxConfig(source, tmp_path / "sandbox-allowed", allow_repo_root=True)
    )
    assert not (layout.src / ".git").exists()


@pytest.mark.parametrize(
    ("module", "proposal_id"),
    [
        ("../escape", "p1"),
        ("demo/module", "p1"),
        ("demo..module", "p1"),
        ("demo.module", "../escape"),
        ("demo.module", "/absolute"),
        ("demo.module", ".."),
    ],
)
def test_proposal_folder_rejects_unsafe_names(tmp_path: Path, module: str, proposal_id: str):
    with pytest.raises(ValueError, match="invalid"):
        build_proposal_folder(tmp_path / "proposals", module, proposal_id)


def test_proposal_folder_rejects_symlinked_module_directory(tmp_path: Path):
    proposals = tmp_path / "proposals"
    proposals.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (proposals / "demo.module").symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink|escapes"):
        build_proposal_folder(proposals, "demo.module", "p1")

    assert not (outside / "p1").exists()


def test_proposal_folder_rejects_symlinked_proposals_root(tmp_path: Path):
    outside = tmp_path / "outside"
    outside.mkdir()
    proposals = tmp_path / "proposals"
    proposals.symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="must not be a symlink"):
        build_proposal_folder(proposals, "demo.module", "p1")


def test_artifact_writer_will_not_follow_preplanted_symlink(tmp_path: Path):
    folder = build_proposal_folder(tmp_path / "proposals", "demo.module", "p1")
    outside = tmp_path / "outside.py"
    outside.write_text("do not replace\n", encoding="utf-8")
    (folder / "before.py").symlink_to(outside)

    with pytest.raises(FileExistsError):
        write_proposal_artifacts(
            folder,
            before_source="before\n",
            after_source="after\n",
            diff_text="diff\n",
            metrics={},
            constraint_grade=[],
            decision={},
            rationale="reason\n",
        )

    assert outside.read_text(encoding="utf-8") == "do not replace\n"


def test_rollback_rejects_module_traversal(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_text("original", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid CPC module"):
        rollback_proposal(
            tmp_path / "proposals",
            "../../outside",
            "proposal-1",
            target,
        )


def test_missing_confinement_backend_fails_closed(monkeypatch):
    monkeypatch.setattr("code_covenant.piranha.execution.sys.platform", "linux")

    with pytest.raises(ConfinementError, match="no supported"):
        require_confinement_backend()


def test_completion_runner_receipts_only_after_regaining_control(tmp_path: Path):
    normal_root = tmp_path / "normal"
    normal_root.mkdir()
    normal = _prepare_completion_receipt(normal_root)
    assert normal.control_dir.parent == normal_root.parent
    assert normal.control_dir != normal_root
    completed = subprocess.run(  # noqa: S603
        [sys.executable, normal.runner, "-c", "assert 2 + 2 == 4"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    _verify_completion_receipt(normal)

    abrupt_root = tmp_path / "abrupt"
    abrupt_root.mkdir()
    abrupt = _prepare_completion_receipt(abrupt_root)
    completed = subprocess.run(  # noqa: S603
        [sys.executable, abrupt.runner, "-c", "raise SystemExit(0)"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    with pytest.raises(ConfinementError, match="completion receipt"):
        _verify_completion_receipt(abrupt)

    _cleanup_completion_receipt(normal)
    _cleanup_completion_receipt(abrupt)
    assert not normal.control_dir.exists()
    assert not abrupt.control_dir.exists()


def test_confinement_environment_reserves_interpreter_authority(tmp_path: Path):
    with pytest.raises(ConfinementError, match="reserved environment key"):
        _sanitized_env(tmp_path, {"PYTHONPATH": "/untrusted"})
    with pytest.raises(ConfinementError, match="reserved environment key"):
        _sanitized_env(tmp_path, {"DYLD_INSERT_LIBRARIES": "/untrusted"})


def test_selected_virtual_environment_is_a_declared_runtime_dependency(tmp_path: Path):
    cwd = tmp_path / "project"
    cwd.mkdir()
    venv = tmp_path / "chosen-venv"
    executable = venv / "bin" / "python"
    executable.parent.mkdir(parents=True)
    executable.write_text("", encoding="utf-8")
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")

    roots = _read_roots(
        (),
        cwd,
        Path(sys.executable).resolve(),
        requested_executable=executable,
    )

    assert venv.resolve() in roots


def test_unmarked_executable_parent_is_not_granted_as_a_read_root(tmp_path: Path):
    cwd = tmp_path / "project"
    cwd.mkdir()
    executable = tmp_path / "arbitrary" / "bin" / "python"
    executable.parent.mkdir(parents=True)
    executable.write_text("", encoding="utf-8")

    roots = _read_roots(
        (),
        cwd,
        Path(sys.executable).resolve(),
        requested_executable=executable,
    )

    assert executable.parent.parent.resolve() not in roots


def test_writable_tree_accounting_does_not_follow_symlinks(tmp_path: Path):
    root = tmp_path / "write-root"
    root.mkdir()
    (root / "small.txt").write_bytes(b"abc")
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"x" * 1000)
    (root / "outside-link").symlink_to(outside)
    (root / "empty-directory").mkdir()

    assert _tree_usage(root) == (3, 3)
