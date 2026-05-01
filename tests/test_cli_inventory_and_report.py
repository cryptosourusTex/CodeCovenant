"""Unit tests for the inventory and report CLIs, plus help/exit-code audit."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from code_covenant.cli import main as root_cli
from code_covenant.reporting import (
    aggregate_inventory,
    format_aggregate_report,
    scan_source,
)
from code_covenant.tools import (
    contractize as contractize_tool,
    inventory as inventory_tool,
    portfolio as portfolio_tool,
    propose as propose_tool,
    report as report_tool,
    validate_cpc_format,
)


def _cpc_block(
    module: str,
    *,
    risk: str = "low",
    cohort: str = "demo",
    authority: str = "draft",
) -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo module.                                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise.                                          ║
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
# ║ risk_level:   {risk:<48.48s} ║
# ║ authority:    {authority:<48.48s} ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       {cohort:<48.48s} ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""


def noop(value: int) -> int:
    return value
'''


def _seed_project(tmp_path: Path) -> Path:
    source = tmp_path / "src"
    source.mkdir()
    (source / "alpha.py").write_text(_cpc_block("demo.alpha", cohort="core"))
    (source / "beta.py").write_text(
        _cpc_block("demo.beta", cohort="core", risk="high", authority="reviewed")
    )
    (source / "gamma.py").write_text(_cpc_block("demo.gamma", cohort="utils"))
    (source / "no_cpc.py").write_text("def noop():\n    return 1\n")
    return source


def test_scan_source_separates_targets_and_missing(tmp_path: Path):
    source = _seed_project(tmp_path)
    scan = scan_source(source)
    assert scan.scanned == 4
    modules = sorted(t.module for t in scan.targets)
    assert modules == ["demo.alpha", "demo.beta", "demo.gamma"]
    assert len(scan.missing_cpc) == 1
    assert scan.missing_cpc[0].name == "no_cpc.py"


def test_aggregate_inventory_counts_fields(tmp_path: Path):
    source = _seed_project(tmp_path)
    scan = scan_source(source)
    agg = aggregate_inventory(scan.targets)
    assert agg["total"] == 3
    assert agg["by_cohort"] == {"core": 2, "utils": 1}
    assert agg["by_risk"] == {"low": 2, "high": 1}


def test_format_aggregate_report_lists_missing_cpc_files(tmp_path: Path):
    source = _seed_project(tmp_path)
    scan = scan_source(source)
    report = format_aggregate_report(scan, title="Test Report")
    assert "# Test Report" in report
    assert "no_cpc.py" in report
    assert "By cohort" in report
    assert "By risk level" in report


def test_inventory_cli_prints_table(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = inventory_tool.main([str(source)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "MODULE" in captured.out
    assert "demo.alpha" in captured.out
    assert "demo.beta" in captured.out


def test_inventory_cli_filters_by_module_glob(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = inventory_tool.main([str(source), "--module", "demo.alpha"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "demo.alpha" in captured.out
    assert "demo.beta" not in captured.out


def test_inventory_cli_filters_by_cohort(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = inventory_tool.main([str(source), "--cohort", "utils"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "demo.gamma" in captured.out
    assert "demo.alpha" not in captured.out


def test_inventory_cli_returns_one_on_empty_filter(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = inventory_tool.main([str(source), "--module", "nothing.matches"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "(no targets)" in captured.out


def test_inventory_cli_json_includes_scan_data(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = inventory_tool.main([str(source), "--json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    payload = json.loads(captured.out)
    assert payload["scanned"] == 4
    assert len(payload["missing_cpc"]) == 1
    assert {t["module"] for t in payload["targets"]} == {
        "demo.alpha", "demo.beta", "demo.gamma"
    }


def test_inventory_cli_show_dumps_single_cpc(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = inventory_tool.main([str(source), "--show", "demo.beta"])
    captured = capsys.readouterr()
    assert exit_code == 0
    data = json.loads(captured.out)
    assert data["module"] == "demo.beta"
    assert data["risk_level"] == "high"


def test_inventory_cli_show_returns_one_when_missing(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = inventory_tool.main([str(source), "--show", "not.real"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "not.real" in captured.err


def test_inventory_cli_returns_two_for_bad_source(tmp_path: Path, capsys):
    exit_code = inventory_tool.main([str(tmp_path / "nowhere")])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "not found" in captured.err


def test_report_cli_prints_markdown_to_stdout(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = report_tool.main([str(source)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "# Code Covenant Report" in captured.out
    assert "By cohort" in captured.out
    assert "demo" in captured.out or "core" in captured.out


def test_report_cli_writes_output_file(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    out_path = tmp_path / "out" / "summary.md"
    exit_code = report_tool.main(
        [str(source), "--output", str(out_path), "--title", "Private Audit"]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert out_path.exists()
    body = out_path.read_text()
    assert "# Private Audit" in body


def test_report_cli_emits_json(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = report_tool.main([str(source), "--json"])
    captured = capsys.readouterr()
    assert exit_code == 0
    payload = json.loads(captured.out)
    assert payload["aggregates"]["total"] == 3
    assert payload["scanned"] == 4
    assert len(payload["missing_cpc"]) == 1


def test_report_cli_returns_two_for_bad_source(tmp_path: Path, capsys):
    exit_code = report_tool.main([str(tmp_path / "nowhere")])
    captured = capsys.readouterr()
    assert exit_code == 2


def test_root_cli_dispatches_to_inventory(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = root_cli(["inventory", str(source)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "demo.alpha" in captured.out


def test_root_cli_dispatches_to_report(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    exit_code = root_cli(["report", str(source)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "# Code Covenant Report" in captured.out


@pytest.mark.parametrize(
    "tool_main",
    [
        validate_cpc_format.main,
        contractize_tool.main,
        inventory_tool.main,
        report_tool.main,
        propose_tool.main,
        portfolio_tool.main,
    ],
)
def test_every_tool_prints_help_and_exits_zero(tool_main, capsys):
    with pytest.raises(SystemExit) as excinfo:
        tool_main(["--help"])
    captured = capsys.readouterr()
    assert excinfo.value.code == 0
    assert "usage:" in captured.out.lower()


def test_root_cli_help_is_available(capsys):
    with pytest.raises(SystemExit) as excinfo:
        root_cli(["--help"])
    captured = capsys.readouterr()
    assert excinfo.value.code == 0
    assert "code-covenant" in captured.out.lower()
    assert "inventory" in captured.out
    assert "report" in captured.out


@pytest.mark.parametrize(
    "tool_main,args",
    [
        (inventory_tool.main, ["/nowhere/not/real"]),
        (report_tool.main, ["/nowhere/not/real"]),
        (contractize_tool.main, ["/nowhere/not/real"]),
        (portfolio_tool.main, ["/nowhere/not/real", "--engine-command", "x"]),
    ],
)
def test_every_tool_returns_nonzero_on_missing_source(tool_main, args, capsys):
    exit_code = tool_main(args)
    capsys.readouterr()
    assert exit_code != 0
