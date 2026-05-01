"""Unit tests for code_covenant.contracts.validator."""

from __future__ import annotations

from code_covenant.contracts.validator import validate_cpc


def _valid() -> dict:
    return {
        "module": "demo.mod",
        "purpose": "A demonstration CPC.",
        "inputs": ["value: int"],
        "outputs": ["result: int"],
        "constraints": ["must not raise"],
        "invariants": ["output deterministic"],
        "side_effects": ["None"],
        "forbidden_changes": ["do not rename fields"],
        "optimization_targets": ["[clarity] keep it small"],
        "risk_level": "low",
        "authority": "draft",
        "source_basis": "human_authored",
        "language": "python",
        "cohort": "demo",
        "super_cohort": "demo_suite",
    }


def _fields_of(issues) -> list[str]:
    return [issue.field for issue in issues]


def test_valid_cpc_reports_no_issues():
    assert validate_cpc(_valid()) == []


def test_missing_required_field_is_reported():
    data = _valid()
    del data["invariants"]
    issues = validate_cpc(data)
    assert "invariants" in _fields_of(issues)


def test_invalid_authority_is_reported():
    data = _valid()
    data["authority"] = "blessed"
    issues = validate_cpc(data)
    assert "authority" in _fields_of(issues)


def test_invalid_source_basis_is_reported():
    data = _valid()
    data["source_basis"] = "made_up"
    assert "source_basis" in _fields_of(validate_cpc(data))


def test_invalid_risk_level_is_reported():
    data = _valid()
    data["risk_level"] = "extreme"
    assert "risk_level" in _fields_of(validate_cpc(data))


def test_invalid_language_is_reported():
    data = _valid()
    data["language"] = "rust"
    assert "language" in _fields_of(validate_cpc(data))


def test_placeholder_in_scalar_is_reported():
    data = _valid()
    data["purpose"] = "TBD"
    assert "purpose" in _fields_of(validate_cpc(data))


def test_placeholder_in_list_item_is_reported():
    data = _valid()
    data["constraints"] = ["TODO"]
    assert "constraints" in _fields_of(validate_cpc(data))


def test_placeholder_tolerated_only_when_field_value_is_substantive():
    data = _valid()
    data["optimization_targets"] = ["[clarity] FIXME"]
    assert "optimization_targets" in _fields_of(validate_cpc(data))


def test_empty_list_field_is_reported():
    data = _valid()
    data["inputs"] = []
    assert "inputs" in _fields_of(validate_cpc(data))


def test_empty_scalar_is_reported():
    data = _valid()
    data["cohort"] = "   "
    assert "cohort" in _fields_of(validate_cpc(data))


def test_module_prefix_mismatch_is_reported():
    data = _valid()
    data["module"] = "different.module"
    issues = validate_cpc(data, module_prefix="demo.mod")
    assert "module" in _fields_of(issues)


def test_module_prefix_match_passes():
    data = _valid()
    data["module"] = "demo.mod.sub_thing"
    issues = validate_cpc(data, module_prefix="demo.mod")
    assert "module" not in _fields_of(issues)


def test_multiple_issues_reported_together():
    data = _valid()
    data["authority"] = "bad"
    data["risk_level"] = "bad"
    data["purpose"] = "TBD"
    fields = _fields_of(validate_cpc(data))
    assert "authority" in fields
    assert "risk_level" in fields
    assert "purpose" in fields
