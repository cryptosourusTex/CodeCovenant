"""Unit tests for code_covenant.contractize.drafter."""

from __future__ import annotations

from pathlib import Path

from code_covenant.contractize.analyzer import analyze_source
from code_covenant.contractize.drafter import (
    draft_cpc_for_section,
    draft_file_cpc,
)
from code_covenant.contracts.validator import validate_cpc

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "sample_project"


def _read(relative: str) -> str:
    return (FIXTURE_ROOT / relative).read_text()


def _analysis(relative: str):
    return analyze_source(relative, _read(relative))


def test_file_cpc_validates_cleanly():
    analysis = _analysis("pkg/math_utils.py")
    cpc = draft_file_cpc(
        analysis,
        module_prefix="pkg.math_utils",
        super_cohort="demo_super_cohort",
    )
    assert validate_cpc(cpc, module_prefix="pkg.math_utils") == []


def test_section_cpc_validates_cleanly_for_pure_function():
    analysis = _analysis("pkg/math_utils.py")
    double = next(s for s in analysis.sections if s.name == "double")
    cpc = draft_cpc_for_section(
        double,
        module_prefix="pkg.math_utils",
        super_cohort="demo_super_cohort",
    )
    assert validate_cpc(cpc, module_prefix="pkg.math_utils.double") == []
    assert cpc["risk_level"] == "low"
    assert cpc["side_effects"] == ["None"]


def test_section_cpc_marks_filesystem_risk_high():
    analysis = _analysis("pkg/io_utils.py")
    save_text = next(s for s in analysis.sections if s.name == "save_text")
    cpc = draft_cpc_for_section(
        save_text,
        module_prefix="pkg.io_utils",
        super_cohort="demo_super_cohort",
    )
    assert cpc["risk_level"] == "high"
    assert any("filesystem" in entry.lower() for entry in cpc["side_effects"])


def test_verb_heuristic_picks_accuracy_for_save():
    analysis = _analysis("pkg/io_utils.py")
    save_text = next(s for s in analysis.sections if s.name == "save_text")
    cpc = draft_cpc_for_section(
        save_text,
        module_prefix="pkg.io_utils",
        super_cohort="demo_super_cohort",
    )
    tags = [entry.split("]")[0].strip("[") for entry in cpc["optimization_targets"]]
    assert "efficiency" in tags or "durability" in tags


def test_class_section_cpc_uses_class_module_path():
    analysis = _analysis("pkg/io_utils.py")
    greeter = next(s for s in analysis.sections if s.name == "Greeter")
    cpc = draft_cpc_for_section(
        greeter,
        module_prefix="pkg.io_utils",
        super_cohort="demo_super_cohort",
    )
    assert cpc["module"] == "pkg.io_utils.Greeter"
    assert cpc["outputs"] == ["Instances of Greeter."]


def test_method_section_cpc_uses_parent_class_in_path():
    analysis = _analysis("pkg/io_utils.py")
    greet = next(
        s for s in analysis.sections if s.name == "greet" and s.parent_class == "Greeter"
    )
    cpc = draft_cpc_for_section(
        greet,
        module_prefix="pkg.io_utils",
        super_cohort="demo_super_cohort",
    )
    assert cpc["module"] == "pkg.io_utils.Greeter.greet"
    assert "Do not change inheritance or override contracts." in cpc["forbidden_changes"]


def test_purpose_uses_docstring_first_line_when_present():
    analysis = _analysis("pkg/math_utils.py")
    double = next(s for s in analysis.sections if s.name == "double")
    cpc = draft_cpc_for_section(
        double,
        module_prefix="pkg.math_utils",
        super_cohort="demo_super_cohort",
    )
    assert cpc["purpose"].startswith("Return twice")


def test_purpose_falls_back_when_no_docstring():
    analysis = _analysis("pkg/math_utils.py")
    triple = next(s for s in analysis.sections if s.name == "triple")
    cpc = draft_cpc_for_section(
        triple,
        module_prefix="pkg.math_utils",
        super_cohort="demo_super_cohort",
    )
    assert "triple" in cpc["purpose"]
    assert cpc["authority"] == "draft"
    assert cpc["source_basis"] == "implementation_draft"
