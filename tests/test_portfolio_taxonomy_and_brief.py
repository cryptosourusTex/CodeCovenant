"""Unit tests for portfolio.taxonomy and portfolio.brief."""

from __future__ import annotations

import json
from pathlib import Path

from code_covenant.portfolio.brief import write_brief_artifacts
from code_covenant.portfolio.inventory import TargetRecord
from code_covenant.portfolio.taxonomy import FAILURE_DIMENSIONS, classify_outcome


def test_classify_engine_error_short_circuits():
    dims = classify_outcome(
        engine_ok=False,
        engine_error="boom",
        proposal_decision=None,
        metrics=None,
        constraint_grades=None,
        risk_grade=None,
    )
    assert dims == ["engine_error"]


def test_classify_merge_returns_empty():
    dims = classify_outcome(
        engine_ok=True,
        engine_error="",
        proposal_decision="merge",
        metrics={},
        constraint_grades=[],
        risk_grade="low",
    )
    assert dims == []


def test_classify_compile_fail_and_test_fail():
    metrics = {
        "compile": {"ok": False},
        "test": {"ok": False},
    }
    dims = classify_outcome(
        engine_ok=True,
        engine_error="",
        proposal_decision="reject",
        metrics=metrics,
        constraint_grades=[],
        risk_grade="low",
    )
    assert "compile_fail" in dims
    assert "test_fail" in dims


def test_classify_constraint_drop_and_partial():
    grades = [
        {"grade": "FAIL", "text": "one"},
        {"grade": "PARTIAL", "text": "two"},
        {"grade": "PASS", "text": "three"},
    ]
    dims = classify_outcome(
        engine_ok=True,
        engine_error="",
        proposal_decision="reject",
        metrics={},
        constraint_grades=grades,
        risk_grade="low",
    )
    assert "constraint_drop" in dims
    assert "constraint_partial" in dims


def test_classify_risk_blocked_on_review_plus_high_risk():
    dims = classify_outcome(
        engine_ok=True,
        engine_error="",
        proposal_decision="review",
        metrics={},
        constraint_grades=[{"grade": "PASS"}],
        risk_grade="critical",
    )
    assert "risk_blocked" in dims


def test_classify_review_policy_when_clean():
    dims = classify_outcome(
        engine_ok=True,
        engine_error="",
        proposal_decision="review",
        metrics={},
        constraint_grades=[{"grade": "PASS"}],
        risk_grade="low",
    )
    assert "review_policy" in dims


def test_classify_after_cpc_invalid_flagged():
    metrics = {"after_validator_issues": ["purpose: placeholder value 'TBD'"]}
    dims = classify_outcome(
        engine_ok=True,
        engine_error="",
        proposal_decision="reject",
        metrics=metrics,
        constraint_grades=[],
        risk_grade="low",
    )
    assert "after_cpc_invalid" in dims


def test_failure_dimensions_covers_expected_keys():
    for key in ("compile_fail", "test_fail", "constraint_drop", "risk_blocked"):
        assert key in FAILURE_DIMENSIONS


def _target(module: str) -> TargetRecord:
    return TargetRecord(
        module=module,
        file_path=Path(f"/tmp/{module}.py"),
        cpc={"module": module, "risk_level": "low"},
    )


def _attempt(
    target_module: str,
    decision: str | None,
    *,
    engine_ok: bool = True,
    engine: str = "shell",
    prompt_id: str = "p1",
    dims: list[str] | None = None,
    duration: float = 0.1,
) -> dict:
    return {
        "attempt_index": 0,
        "timestamp": "20260423T000000Z",
        "target_module": target_module,
        "engine": engine,
        "prompt_id": prompt_id,
        "engine_ok": engine_ok,
        "engine_error": "" if engine_ok else "engine boom",
        "decision": decision,
        "reason": "",
        "risk": "low",
        "constraint_grades": ["PASS"],
        "failure_dimensions": dims or [],
        "duration_s": duration,
    }


def test_brief_artifacts_written_even_when_empty(tmp_path: Path):
    paths = write_brief_artifacts(
        output_dir=tmp_path,
        targets=[_target("pkg.a")],
        attempts=[],
        started_at="2026-04-23T12:00:00",
        ended_at="2026-04-23T12:00:05",
        duration_s=5.0,
    )
    for key in ("brief", "heatmap", "analytics"):
        assert paths[key].exists()
    brief = paths["brief"].read_text()
    assert "Morning Brief" in brief


def test_failure_heatmap_counts_by_dimension(tmp_path: Path):
    targets = [_target("pkg.a"), _target("pkg.b")]
    attempts = [
        _attempt("pkg.a", "reject", dims=["compile_fail"]),
        _attempt("pkg.a", "reject", dims=["compile_fail"]),
        _attempt("pkg.b", "reject", dims=["constraint_drop"]),
    ]
    paths = write_brief_artifacts(
        output_dir=tmp_path,
        targets=targets,
        attempts=attempts,
        started_at="t0", ended_at="t1", duration_s=1.0,
    )
    heatmap = json.loads(paths["heatmap"].read_text())
    assert heatmap["dimensions_total"]["compile_fail"] == 2
    assert heatmap["dimensions_total"]["constraint_drop"] == 1
    assert heatmap["per_target"]["pkg.a"]["compile_fail"] == 2


def test_prompt_analytics_groups_by_prompt_id(tmp_path: Path):
    attempts = [
        _attempt("pkg.a", "merge", prompt_id="p1", dims=[]),
        _attempt("pkg.a", "reject", prompt_id="p1", dims=["compile_fail"]),
        _attempt("pkg.b", "review", prompt_id="p2", dims=["review_policy"]),
    ]
    paths = write_brief_artifacts(
        output_dir=tmp_path,
        targets=[_target("pkg.a"), _target("pkg.b")],
        attempts=attempts,
        started_at="t0", ended_at="t1", duration_s=1.0,
    )
    analytics = json.loads(paths["analytics"].read_text())
    assert analytics["p1"]["attempts"] == 2
    assert analytics["p1"]["merges"] == 1
    assert analytics["p1"]["rejects"] == 1
    assert analytics["p2"]["reviews"] == 1


def test_brief_lists_unvisited_targets(tmp_path: Path):
    targets = [_target("pkg.a"), _target("pkg.unseen")]
    attempts = [_attempt("pkg.a", "merge")]
    paths = write_brief_artifacts(
        output_dir=tmp_path,
        targets=targets,
        attempts=attempts,
        started_at="t0", ended_at="t1", duration_s=1.0,
    )
    brief = paths["brief"].read_text()
    assert "pkg.unseen" in brief
