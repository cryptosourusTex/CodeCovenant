"""Integration tests for the validate_cpc_format tool and the self-validation gate."""

from __future__ import annotations

from pathlib import Path

import pytest

from code_covenant.tools.validate_cpc_format import (
    _DEFAULT_EXCLUDES,
    main as validate_main,
    validate_file,
    validate_path,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE_ROOT = REPO_ROOT / "code_covenant"
EXAMPLES_GOOD = REPO_ROOT / "examples" / "cpc_good"
EXAMPLES_BAD = REPO_ROOT / "examples" / "cpc_bad"


def test_self_validation_code_covenant_package_passes():
    reports = validate_path(PACKAGE_ROOT, REPO_ROOT, _DEFAULT_EXCLUDES)
    failing = [r for r in reports if not r.ok]
    assert not failing, "\n".join(
        f"{r.path}: {r.issues}" for r in failing
    )


def test_valid_example_passes():
    path = EXAMPLES_GOOD / "python_valid_module.py"
    report = validate_file(path, REPO_ROOT)
    assert report.ok, report.issues


def test_bad_example_missing_field_fails():
    path = EXAMPLES_BAD / "missing_required_field.py"
    report = validate_file(path, REPO_ROOT)
    assert not report.ok
    joined = "\n".join(report.issues)
    assert "invariants" in joined


def test_bad_example_placeholder_values_fails():
    path = EXAMPLES_BAD / "placeholder_values.py"
    report = validate_file(path, REPO_ROOT)
    assert not report.ok
    joined = "\n".join(report.issues)
    assert "purpose" in joined


def test_bad_example_wrong_authority_fails():
    path = EXAMPLES_BAD / "wrong_authority.py"
    report = validate_file(path, REPO_ROOT)
    assert not report.ok
    joined = "\n".join(report.issues)
    assert "authority" in joined


def test_file_with_no_cpc_fails(tmp_path: Path):
    target = tmp_path / "no_cpc.py"
    target.write_text("def foo():\n    return 1\n")
    report = validate_file(target, tmp_path)
    assert not report.ok
    assert any("no CPC" in issue for issue in report.issues)


def test_cli_main_returns_zero_for_valid_package(capsys):
    exit_code = validate_main([str(PACKAGE_ROOT)])
    captured = capsys.readouterr()
    assert exit_code == 0, captured.out + captured.err


def test_cli_main_returns_one_for_bad_example(capsys):
    exit_code = validate_main([str(EXAMPLES_BAD / "missing_required_field.py")])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "FAIL" in captured.out


def test_cli_main_rejects_nonexistent_path(capsys):
    exit_code = validate_main(["/no/such/path/here/at/all"])
    assert exit_code == 2


@pytest.mark.parametrize("fragment", ["__pycache__", ".git", "node_modules", "cpc_bad"])
def test_default_excludes_contain_common_noise(fragment: str):
    assert fragment in _DEFAULT_EXCLUDES
