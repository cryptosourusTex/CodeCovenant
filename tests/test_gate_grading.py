"""Unit tests for code_covenant.gate.grading."""

from __future__ import annotations

from code_covenant.gate.gates import GateResult
from code_covenant.gate.grading import (
    Decision,
    decide,
    grade_constraints,
    grade_risk,
)


def _ok(name: str) -> GateResult:
    return GateResult(name=name, ok=True, duration_s=0.01, exit_code=0)


def _fail(name: str, error: str = "boom") -> GateResult:
    return GateResult(name=name, ok=False, duration_s=0.01, error=error)


def _cpc(**overrides) -> dict:
    base = {
        "module": "demo.mod",
        "constraints": ["C1", "C2", "C3"],
        "risk_level": "low",
        "authority": "draft",
    }
    base.update(overrides)
    return base


def test_grade_constraints_all_pass_when_identical():
    grades = grade_constraints(_cpc(), _cpc())
    assert [g.grade for g in grades] == ["PASS", "PASS", "PASS"]


def test_grade_constraints_partial_on_normalized_match():
    before = _cpc(constraints=["Must Not Raise."])
    after = _cpc(constraints=["must not raise"])
    grades = grade_constraints(before, after)
    assert [g.grade for g in grades] == ["PARTIAL"]


def test_grade_constraints_fail_when_constraint_dropped():
    before = _cpc(constraints=["C1", "C2"])
    after = _cpc(constraints=["C1"])
    grades = grade_constraints(before, after)
    assert [g.grade for g in grades] == ["PASS", "FAIL"]


def test_grade_constraints_fail_when_before_cpc_missing():
    grades = grade_constraints(None, _cpc())
    assert grades and grades[0].grade == "FAIL"


def test_grade_constraints_fail_when_after_cpc_missing():
    grades = grade_constraints(_cpc(), None)
    assert all(g.grade == "FAIL" for g in grades)


def test_grade_risk_reads_risk_level():
    assert grade_risk(_cpc(risk_level="high")) == "high"
    assert grade_risk(_cpc(risk_level="low")) == "low"


def test_grade_risk_defaults_to_critical_when_missing():
    assert grade_risk(None) == "critical"
    assert grade_risk({"module": "demo"}) == "critical"


def test_decide_rejects_on_compile_failure():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(_fail("compile"), None, None, grades, "low", "auto")
    assert verdict.outcome == "reject"
    assert "compile" in verdict.reason.lower()


def test_decide_rejects_on_test_failure():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(_ok("compile"), _fail("tests"), None, grades, "low", "auto")
    assert verdict.outcome == "reject"


def test_decide_rejects_on_fail_constraint():
    grades = grade_constraints(
        _cpc(constraints=["C1", "C2"]), _cpc(constraints=["C1"])
    )
    verdict = decide(_ok("compile"), None, None, grades, "low", "auto")
    assert verdict.outcome == "reject"


def test_decide_review_on_partial_constraint():
    grades = grade_constraints(
        _cpc(constraints=["Must Not Raise."]), _cpc(constraints=["must not raise"])
    )
    verdict = decide(_ok("compile"), None, None, grades, "low", "auto")
    assert verdict.outcome == "review"


def test_decide_review_when_risk_is_high():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(_ok("compile"), None, None, grades, "high", "auto")
    assert verdict.outcome == "review"


def test_decide_review_when_risk_is_critical():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(_ok("compile"), None, None, grades, "critical", "auto")
    assert verdict.outcome == "review"


def test_decide_merge_when_auto_and_all_clean():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(_ok("compile"), _ok("tests"), None, grades, "low", "auto")
    assert verdict.outcome == "merge"


def test_decide_review_when_merge_mode_review():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(_ok("compile"), None, None, grades, "low", "review")
    assert verdict.outcome == "review"


def test_decide_review_when_merge_mode_never():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(_ok("compile"), None, None, grades, "low", "never")
    assert verdict.outcome == "review"


def test_decide_rejects_when_after_cpc_has_validator_issues():
    grades = grade_constraints(_cpc(), _cpc())
    verdict = decide(
        _ok("compile"), None, None, grades, "low", "auto",
        after_validator_issues=["purpose: placeholder value 'TBD'"],
    )
    assert verdict.outcome == "reject"


def test_decision_rejects_bad_outcomes():
    import pytest

    with pytest.raises(ValueError):
        Decision("wat", "not a valid outcome")
