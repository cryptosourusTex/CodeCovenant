"""End-to-end integration tests for the proposal gate pipeline."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import pytest

from code_covenant.gate.ledger import read_ledger
from code_covenant.gate.pipeline import (
    ProposalConfig,
    evaluate_proposal,
    rollback_proposal,
)
from code_covenant.tools.propose import main as cli_main


def _cpc_block(
    *,
    module: str = "demo.mod",
    risk_level: str = "low",
    constraints: list[str] | None = None,
) -> str:
    constraints = constraints or ["Must not raise on int input."]
    constraint_lines = "\n".join(f"# ║   - {c:<58.58s} ║" for c in constraints)
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo purpose.                                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
{constraint_lines}
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output deterministic                                     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change the signature.                             ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep it small                                  ║
# ║                                                              ║
# ║ risk_level:   {risk_level:<48.48s} ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""
'''


def _target_file(
    tmp_path: Path,
    body: str,
    *,
    module: str = "demo.mod",
    risk_level: str = "low",
    constraints: list[str] | None = None,
) -> Path:
    target = tmp_path / "target.py"
    target.write_text(
        _cpc_block(module=module, risk_level=risk_level, constraints=constraints) + body
    )
    return target


def _config(tmp_path: Path, target: Path, after: str, **overrides) -> ProposalConfig:
    defaults = dict(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
    )
    defaults.update(overrides)
    return ProposalConfig(**defaults)


def test_clean_proposal_merges_under_auto_mode(tmp_path: Path):
    original_body = "def double(value: int) -> int:\n    return value * 2\n"
    target = _target_file(tmp_path, original_body)
    after = target.read_text().replace("return value * 2", "return value + value")
    result = evaluate_proposal(_config(tmp_path, target, after))
    assert result.decision == "merge"
    assert result.merged is True
    assert target.read_text() == after


def test_compile_failure_rejects_and_rolls_back(tmp_path: Path):
    body = "def double(value: int) -> int:\n    return value * 2\n"
    target = _target_file(tmp_path, body)
    original_bytes = target.read_bytes()
    broken_after = target.read_text() + "def oops(:\n    pass\n"
    result = evaluate_proposal(_config(tmp_path, target, broken_after))
    assert result.decision == "reject"
    assert target.read_bytes() == original_bytes
    assert not result.merged


def test_dropped_constraint_rejects(tmp_path: Path):
    target = _target_file(
        tmp_path,
        "def double(value: int) -> int:\n    return value * 2\n",
        constraints=["Must not raise on int input.", "Must be pure."],
    )
    after = _cpc_block(constraints=["Must not raise on int input."]) + (
        "def double(value: int) -> int:\n    return value * 2\n"
    )
    result = evaluate_proposal(_config(tmp_path, target, after))
    assert result.decision == "reject"
    assert any(g["grade"] == "FAIL" for g in result.constraint_grades)


def test_high_risk_routes_to_review_even_when_clean(tmp_path: Path):
    target = _target_file(
        tmp_path,
        "def save(path: str) -> None:\n    return None\n",
        risk_level="high",
    )
    after = target.read_text().replace("return None", "return")
    result = evaluate_proposal(_config(tmp_path, target, after, merge_mode="auto"))
    assert result.decision == "review"
    assert result.merged is False


def test_default_review_mode_does_not_merge_even_when_clean(tmp_path: Path):
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    after = target.read_text().replace("return v * 2", "return v + v")
    result = evaluate_proposal(_config(tmp_path, target, after, merge_mode="review"))
    assert result.decision == "review"
    assert result.merged is False


def test_proposal_folder_contains_all_required_artifacts(tmp_path: Path):
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    after = target.read_text().replace("return v * 2", "return v + v")
    result = evaluate_proposal(_config(tmp_path, target, after))
    folder = result.folder
    for name in (
        "before.py",
        "after.py",
        "diff.patch",
        "metrics.json",
        "constraint_grade.json",
        "decision.json",
        "rationale.md",
    ):
        assert (folder / name).exists(), f"missing artifact: {name}"


def test_ledger_records_every_run(tmp_path: Path):
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    after = target.read_text().replace("return v * 2", "return v + v")
    evaluate_proposal(_config(tmp_path, target, after))
    evaluate_proposal(_config(tmp_path, target, after))
    entries = read_ledger(tmp_path / "ledger.jsonl")
    assert len(entries) == 2
    assert all("decision" in e for e in entries)


def test_rollback_restores_target(tmp_path: Path):
    body = "def double(v: int) -> int:\n    return v * 2\n"
    target = _target_file(tmp_path, body)
    original_bytes = target.read_bytes()
    after = target.read_text().replace("return v * 2", "return v + v")
    result = evaluate_proposal(_config(tmp_path, target, after))
    assert result.merged is True
    assert target.read_bytes() != original_bytes
    rollback_proposal(tmp_path / "proposals", result.module, result.proposal_id, target)
    assert target.read_bytes() == original_bytes


def test_rollback_missing_proposal_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        rollback_proposal(tmp_path / "nothing", "mod", "id", tmp_path / "target.py")


def test_intra_run_checkpoint_is_cleaned_up_after_restore(tmp_path: Path):
    """`checkpoint.py` is the apply/restore checkpoint used while a test or
    benchmark gate runs. After the run it is redundant (before.py is the
    canonical rollback artifact) and must be removed so proposal folders
    don't accumulate duplicated bytes per attempt."""
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    after = target.read_text().replace("return v * 2", "return v + v")
    bench_cmd = f"{shlex.quote(sys.executable)} -c \"print('METRIC: x 1')\""
    result = evaluate_proposal(_config(tmp_path, target, after, benchmark_command=bench_cmd))
    assert (result.folder / "before.py").exists()
    assert not (result.folder / "checkpoint.py").exists()


def test_test_gate_integration_rejects_failing_tests(tmp_path: Path):
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    after = target.read_text().replace("return v * 2", "return v + v")
    failing_cmd = f'{shlex.quote(sys.executable)} -c "import sys; sys.exit(1)"'
    result = evaluate_proposal(_config(tmp_path, target, after, test_command=failing_cmd))
    assert result.decision == "reject"
    assert target.read_text() != after  # rollback happened


def test_benchmark_gate_integration_rejects_nonzero_exit(tmp_path: Path):
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    before = target.read_text()
    after = before.replace("return v * 2", "return v + v")
    failing_cmd = f'{shlex.quote(sys.executable)} -c "import sys; sys.exit(7)"'
    result = evaluate_proposal(_config(tmp_path, target, after, benchmark_command=failing_cmd))
    assert result.decision == "reject"
    assert "benchmark gate failed" in result.reason
    assert target.read_text() == before


def test_metrics_json_contains_expected_keys(tmp_path: Path):
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    after = target.read_text().replace("return v * 2", "return v + v")
    result = evaluate_proposal(_config(tmp_path, target, after))
    metrics = json.loads((result.folder / "metrics.json").read_text())
    assert "compile" in metrics
    assert "diff_summary" in metrics
    assert "risk" in metrics


def test_cli_evaluate_reports_decision(tmp_path: Path, capsys):
    target = _target_file(tmp_path, "def double(v: int) -> int:\n    return v * 2\n")
    after_path = tmp_path / "after.py"
    after_path.write_text(target.read_text().replace("return v * 2", "return v + v"))
    exit_code = cli_main(
        [
            "evaluate",
            str(target),
            "--after",
            str(after_path),
            "--proposals-dir",
            str(tmp_path / "proposals"),
            "--ledger",
            str(tmp_path / "ledger.jsonl"),
            "--merge-mode",
            "auto",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "decision:" in captured.out
    assert "merged:" in captured.out


def test_cli_rollback_restores_from_proposal(tmp_path: Path, capsys):
    body = "def double(v: int) -> int:\n    return v * 2\n"
    target = _target_file(tmp_path, body)
    original_bytes = target.read_bytes()
    after_path = tmp_path / "after.py"
    after_path.write_text(target.read_text().replace("return v * 2", "return v + v"))
    cli_main(
        [
            "evaluate",
            str(target),
            "--after",
            str(after_path),
            "--proposals-dir",
            str(tmp_path / "proposals"),
            "--ledger",
            str(tmp_path / "ledger.jsonl"),
            "--merge-mode",
            "auto",
        ]
    )
    assert target.read_bytes() != original_bytes
    ledger_entries = read_ledger(tmp_path / "ledger.jsonl")
    proposal_id = ledger_entries[-1]["proposal_id"]
    module = ledger_entries[-1]["module"]
    exit_code = cli_main(
        [
            "rollback",
            module,
            proposal_id,
            str(target),
            "--proposals-dir",
            str(tmp_path / "proposals"),
        ]
    )
    assert exit_code == 0
    assert target.read_bytes() == original_bytes
