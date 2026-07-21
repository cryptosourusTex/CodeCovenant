"""Tests for the Phase 10 Piranha Lab."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from code_covenant.piranha.champion import ChampionState, ChampionTable
from code_covenant.piranha.lab import LabConfig, run_lab
from code_covenant.piranha.lineage import analyze_lineages
from code_covenant.piranha.sandbox import (
    SandboxConfig,
    SandboxError,
    materialize_sandbox,
    validate_contained,
)
from code_covenant.portfolio.engines import ShellEngine
from code_covenant.tools.piranha import main as cli_main

# The interpreter path can contain spaces (e.g. a venv under
# "Application Support/"). ShellEngine shlex.split()s its command template, so an
# unquoted `sys.executable` gets torn into two argv entries and the engine
# subprocess never runs — the sole source of this suite's historical
# environment-dependent flakiness. Quoting it is a determinism fix, not a
# behaviour change: the assertions below are unchanged.
_PY = shlex.quote(sys.executable)


def _cpc_block(module: str) -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Compute doubles of the input.                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on int input.                             ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output deterministic.                                    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change signature.                                 ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep it small                                  ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""
'''


def _seed_source(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    source.mkdir()
    (source / "alpha.py").write_text(
        _cpc_block("demo.alpha") + "def double(value: int) -> int:\n    return value * 2\n"
    )
    return source


def _write_optimizer(tmp_path: Path) -> Path:
    script = tmp_path / "optimizer.py"
    script.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "a = p.parse_args()\n"
        "src = pathlib.Path(a.before).read_text()\n"
        "src = src.replace('return value * 2', 'return value + value')\n"
        "pathlib.Path(a.after).write_text(src)\n"
    )
    return script


def test_validate_contained_accepts_child(tmp_path: Path):
    root = tmp_path / "sandbox"
    root.mkdir()
    child = root / "sub" / "x.py"
    child.parent.mkdir(parents=True)
    child.write_text("")
    validate_contained(child, root)  # must not raise


def test_validate_contained_rejects_outside(tmp_path: Path):
    root = tmp_path / "sandbox"
    root.mkdir()
    with pytest.raises(SandboxError):
        validate_contained(tmp_path / "outside.py", root)


def test_materialize_sandbox_copies_source(tmp_path: Path):
    source = _seed_source(tmp_path)
    sandbox = tmp_path / "sbx"
    layout = materialize_sandbox(SandboxConfig(source_root=source, sandbox_root=sandbox))
    assert layout.src.exists()
    assert (layout.src / "alpha.py").exists()
    assert layout.root == sandbox.resolve()
    assert layout.proposals_dir.exists()
    assert layout.workdir_root.exists()


def test_materialize_sandbox_refuses_overlapping_roots(tmp_path: Path):
    source = _seed_source(tmp_path)
    with pytest.raises(SandboxError):
        materialize_sandbox(SandboxConfig(source_root=source, sandbox_root=source / "inside"))


def test_materialize_sandbox_refuses_repo_root_without_flag(tmp_path: Path):
    source = _seed_source(tmp_path)
    (source / ".git").mkdir()
    with pytest.raises(SandboxError):
        materialize_sandbox(SandboxConfig(source_root=source, sandbox_root=tmp_path / "sbx"))


def test_materialize_sandbox_allows_repo_root_when_flag_set(tmp_path: Path):
    source = _seed_source(tmp_path)
    (source / ".git").mkdir()
    layout = materialize_sandbox(
        SandboxConfig(
            source_root=source,
            sandbox_root=tmp_path / "sbx",
            allow_repo_root=True,
        )
    )
    assert layout.root.exists()
    # .git should have been ignored by the copy filter.
    assert not (layout.src / ".git").exists()


def test_champion_state_records_merge():
    state = ChampionState(module="demo.a")
    state.record(proposal_id="p1", decision="merge", proposal_folder="/tmp/p1")
    assert state.champion_proposal_id == "p1"
    assert state.merges == 1
    assert state.rejection_streak == 0


def test_champion_state_tracks_rejection_streak():
    state = ChampionState(module="demo.a")
    state.record(proposal_id="p1", decision="reject", proposal_folder=None)
    state.record(proposal_id="p2", decision="reject", proposal_folder=None)
    assert state.rejection_streak == 2
    assert state.champion_proposal_id is None


def test_champion_table_roundtrip(tmp_path: Path):
    table = ChampionTable()
    table.record_attempt(
        module="demo.a",
        proposal_id="p1",
        decision="merge",
        proposal_folder=None,
    )
    path = tmp_path / "state.json"
    table.save(path)
    loaded = ChampionTable.load(path)
    assert loaded.entries["demo.a"].merges == 1


def test_champion_table_summary_with_no_entries():
    table = ChampionTable()
    summary = table.summary()
    assert summary["targets"] == 0


def test_analyze_lineages_finds_best_and_worst():
    ledger = [
        {
            "proposal_id": "p1",
            "parent_proposal_id": None,
            "module": "a",
            "decision": "merge",
            "merged": True,
            "reason": "",
        },
        {
            "proposal_id": "p2",
            "parent_proposal_id": "p1",
            "module": "a",
            "decision": "merge",
            "merged": True,
            "reason": "",
        },
        {
            "proposal_id": "p3",
            "parent_proposal_id": "p2",
            "module": "a",
            "decision": "reject",
            "merged": False,
            "reason": "",
        },
        {
            "proposal_id": "p4",
            "parent_proposal_id": "p3",
            "module": "a",
            "decision": "reject",
            "merged": False,
            "reason": "",
        },
        {
            "proposal_id": "p5",
            "parent_proposal_id": "p4",
            "module": "a",
            "decision": "reject",
            "merged": False,
            "reason": "",
        },
    ]
    report = analyze_lineages(ledger)
    assert report.best_lineage == ["p1", "p2"]
    assert report.worst_lineage == ["p3", "p4", "p5"]
    assert any(len(chain) >= 3 for chain in report.poisoned_lineages)


def test_analyze_lineages_tolerates_missing_parent():
    ledger = [
        {
            "proposal_id": "p1",
            "parent_proposal_id": "ghost",
            "module": "a",
            "decision": "merge",
            "merged": True,
        },
    ]
    report = analyze_lineages(ledger)
    assert report.total_nodes == 1
    assert report.best_lineage == ["p1"]


def test_run_lab_refuses_without_confirmation(tmp_path: Path):
    source = _seed_source(tmp_path)
    engine = ShellEngine(command_template="echo hi")
    config = LabConfig(
        source_root=source,
        sandbox_root=tmp_path / "sbx",
        engine=engine,
        rounds=1,
    )
    with pytest.raises(SandboxError):
        run_lab(config)


def test_run_lab_end_to_end(tmp_path: Path):
    source = _seed_source(tmp_path)
    optimizer = _write_optimizer(tmp_path)
    engine = ShellEngine(
        command_template=(f"{_PY} {optimizer} --before {{before}} --after {{after}}")
    )
    config = LabConfig(
        source_root=source,
        sandbox_root=tmp_path / "sbx",
        engine=engine,
        confirm_sandbox_destructive=True,
        rounds=2,
        duration_s=5.0,
        max_attempts_per_round=2,
        require_process_confinement=False,
    )
    result = run_lab(config)
    assert result.total_attempts >= 1
    assert result.layout.root.exists()
    assert result.report_path.exists()
    assert result.champion_state_path.exists()
    # Source must be untouched.
    assert (source / "alpha.py").read_text().count("value * 2") == 1


def test_run_lab_writes_lab_report_content(tmp_path: Path):
    source = _seed_source(tmp_path)
    optimizer = _write_optimizer(tmp_path)
    engine = ShellEngine(
        command_template=(f"{_PY} {optimizer} --before {{before}} --after {{after}}")
    )
    config = LabConfig(
        source_root=source,
        sandbox_root=tmp_path / "sbx",
        engine=engine,
        confirm_sandbox_destructive=True,
        rounds=1,
        duration_s=5.0,
        max_attempts_per_round=1,
        require_process_confinement=False,
    )
    result = run_lab(config)
    body = result.report_path.read_text()
    assert "# Piranha Lab Report" in body
    assert "Best lineage" in body
    assert "Worst lineage" in body
    assert "Champion state" in body


def test_run_lab_champion_state_reflects_merges(tmp_path: Path):
    source = _seed_source(tmp_path)
    optimizer = _write_optimizer(tmp_path)
    engine = ShellEngine(
        command_template=(f"{_PY} {optimizer} --before {{before}} --after {{after}}")
    )
    config = LabConfig(
        source_root=source,
        sandbox_root=tmp_path / "sbx",
        engine=engine,
        confirm_sandbox_destructive=True,
        rounds=1,
        duration_s=5.0,
        max_attempts_per_round=1,
        require_process_confinement=False,
    )
    result = run_lab(config)
    assert "demo.alpha" in result.champion_table.entries
    state = json.loads(result.champion_state_path.read_text())
    assert "demo.alpha" in state["entries"]


def test_cli_piranha_refuses_without_confirmation_flag(tmp_path: Path, capsys):
    source = _seed_source(tmp_path)
    exit_code = cli_main(
        [
            str(source),
            "--sandbox-root",
            str(tmp_path / "sbx"),
            "--engine-command",
            "echo hi",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 3
    assert "--i-understand" in captured.err


def test_cli_piranha_runs_with_confirmation(tmp_path: Path, capsys, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "alpha.py").write_text(
        _cpc_block("demo.alpha")
        + "def is_ready(value: object) -> bool:\n"
        + "    if value:\n"
        + "        return True\n"
        + "    else:\n"
        + "        return False\n"
    )
    (source / "test_alpha.py").write_text(
        "from alpha import is_ready\nassert is_ready(1) is True\nassert is_ready([]) is False\n"
    )

    def _fake_confined(argv, *, cwd, timeout_s, policy):
        del policy
        return subprocess.run(  # noqa: S603
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )

    monkeypatch.setattr("code_covenant.piranha.execution.run_confined", _fake_confined)
    monkeypatch.setattr(
        "code_covenant.piranha.execution.require_confinement_backend",
        lambda: None,
    )
    exit_code = cli_main(
        [
            str(source),
            "--sandbox-root",
            str(tmp_path / "sbx"),
            "--i-understand-piranha-is-destructive",
            "--test-command",
            f"{_PY} test_alpha.py",
            "--rounds",
            "1",
            "--duration",
            "5",
            "--max-attempts-per-round",
            "1",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "sandbox:" in captured.out
    assert "report:" in captured.out
    assert "merges:      1" in captured.out


def test_cli_piranha_refuses_without_behavior_oracle(tmp_path: Path, capsys):
    source = _seed_source(tmp_path)
    exit_code = cli_main(
        [
            str(source),
            "--sandbox-root",
            str(tmp_path / "sbx"),
            "--i-understand-piranha-is-destructive",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "--test-command" in captured.err


def test_cli_piranha_rejects_missing_source(tmp_path: Path, capsys):
    exit_code = cli_main(
        [
            str(tmp_path / "nowhere"),
            "--sandbox-root",
            str(tmp_path / "sbx"),
            "--i-understand-piranha-is-destructive",
            "--engine-command",
            "echo hi",
        ]
    )
    assert exit_code == 2


def test_cli_piranha_surfaces_sandbox_error(tmp_path: Path, capsys):
    source = _seed_source(tmp_path)
    # Point sandbox inside the source => SandboxError
    exit_code = cli_main(
        [
            str(source),
            "--sandbox-root",
            str(source / "inside"),
            "--i-understand-piranha-is-destructive",
            "--test-command",
            "python3 -c pass",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "sandbox error" in captured.err
