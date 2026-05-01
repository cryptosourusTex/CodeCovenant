"""End-to-end tests for the contractize pipeline and CLI."""

from __future__ import annotations

import json
from pathlib import Path

from code_covenant.contractize.pipeline import ContractizeConfig, contractize_path
from code_covenant.contracts.validator import validate_cpc
from code_covenant.tools.contractize import main as cli_main

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "sample_project"


def _run_pipeline(tmp_path: Path, mode: str = "inventory"):
    config = ContractizeConfig(
        source=FIXTURE_ROOT,
        output=tmp_path,
        super_cohort="demo_super_cohort",
        mode=mode,
        project_root=FIXTURE_ROOT,
    )
    return contractize_path(config)


def test_pipeline_processes_every_python_file(tmp_path: Path):
    result = _run_pipeline(tmp_path)
    paths = {str(f.path) for f in result.files}
    assert any(p.endswith("math_utils.py") for p in paths)
    assert any(p.endswith("io_utils.py") for p in paths)


def test_pipeline_writes_inventory_manifest_report(tmp_path: Path):
    result = _run_pipeline(tmp_path)
    assert result.inventory_path is not None and result.inventory_path.exists()
    assert result.manifest_path is not None and result.manifest_path.exists()
    assert result.report_path is not None and result.report_path.exists()


def test_inventory_entries_all_validate(tmp_path: Path):
    result = _run_pipeline(tmp_path)
    entries = json.loads(result.inventory_path.read_text())
    assert entries
    for entry in entries:
        assert validate_cpc(entry) == [], f"entry failed: {entry.get('module')}"


def test_manifest_records_file_metadata(tmp_path: Path):
    result = _run_pipeline(tmp_path)
    manifest = json.loads(result.manifest_path.read_text())
    assert manifest["mode"] == "inventory"
    assert manifest["super_cohort"] == "demo_super_cohort"
    assert manifest["total_cpcs"] > 0


def test_annotate_mode_writes_annotated_sources(tmp_path: Path):
    result = _run_pipeline(tmp_path, mode="annotate")
    annotated_files = [f for f in result.files if f.annotated_path]
    assert annotated_files
    for entry in annotated_files:
        assert entry.ast_preserved
        assert entry.compile_ok
        text = entry.annotated_path.read_text()
        assert "\u2554" in text


def test_annotate_mode_preserves_behavior(tmp_path: Path):
    """The annotated source must still produce the same AST as the original."""
    result = _run_pipeline(tmp_path, mode="annotate")
    for entry in result.files:
        if entry.annotated_path is None:
            continue
        original_text = entry.path.read_text()
        annotated_text = entry.annotated_path.read_text()
        import ast as _ast

        original_tree = _ast.dump(_ast.parse(original_text), include_attributes=False)
        annotated_tree = _ast.dump(_ast.parse(annotated_text), include_attributes=False)
        assert original_tree == annotated_tree


def test_cli_main_returns_zero_for_valid_fixture(tmp_path: Path, capsys):
    exit_code = cli_main(
        [
            str(FIXTURE_ROOT),
            "--output",
            str(tmp_path),
            "--super-cohort",
            "demo_super_cohort",
            "--project-root",
            str(FIXTURE_ROOT),
            "--quiet",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 0, captured.out + captured.err


def test_cli_main_returns_two_for_missing_source(tmp_path: Path, capsys):
    exit_code = cli_main([str(tmp_path / "no-such-thing"), "--output", str(tmp_path)])
    assert exit_code == 2
