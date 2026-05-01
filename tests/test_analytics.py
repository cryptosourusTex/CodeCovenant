"""Tests for Phase 11 — analytics research loop."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from code_covenant.analytics.artifacts import (
    build_engine_comparison,
    write_engine_comparison,
    write_noise_floor_report,
    write_pareto_frontier,
    write_recommended_next_run,
)
from code_covenant.analytics.metrics import (
    extract_metrics_from_gate_stdout,
    metrics_delta,
    parse_metric_lines,
)
from code_covenant.analytics.noise_floor import (
    VERDICT_DISCARD,
    VERDICT_INSUFFICIENT,
    VERDICT_KEEP,
    VERDICT_STRONG_KEEP,
    evaluate_noise_floor,
)
from code_covenant.analytics.pareto import (
    compute_pareto_frontier,
    frontier_only,
)
from code_covenant.analytics.pipeline import run_analytics
from code_covenant.analytics.recommendations import (
    RUN_KINDS,
    decide_next_run,
)
from code_covenant.gate.ledger import append_ledger_entry
from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.tools.analytics import main as cli_main


def _cpc_block(module: str = "demo.mod") -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo transform.                                ║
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
# ║   - [speed] lower latency                                    ║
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


def test_parse_metric_lines_extracts_named_values():
    text = "noise\nMETRIC: speed_ms 42.5\njunk\nMETRIC: throughput 1000\n"
    assert parse_metric_lines(text) == {"speed_ms": 42.5, "throughput": 1000.0}


def test_parse_metric_lines_ignores_bad_values():
    assert parse_metric_lines("METRIC: broken notanumber") == {}


def test_parse_metric_lines_empty_input():
    assert parse_metric_lines("") == {}
    assert parse_metric_lines(None) == {}  # type: ignore[arg-type]


def test_extract_metrics_from_gate_stdout():
    gate = {"stdout": "METRIC: latency 1.5\n", "stdout_tail": ""}
    assert extract_metrics_from_gate_stdout(gate) == {"latency": 1.5}


def test_metrics_delta_computes_differences():
    before = {"speed_ms": 100.0, "mem": 50.0}
    after = {"speed_ms": 80.0, "mem": 55.0, "extra": 1.0}
    assert metrics_delta(before, after) == {"speed_ms": -20.0, "mem": 5.0}


def test_evaluate_noise_floor_strong_keep():
    verdict = evaluate_noise_floor(
        baseline_samples=[10.0, 10.1, 9.9, 10.0, 10.0],
        candidate_samples=[20.0, 20.1, 19.8, 20.0, 20.1],
    )
    assert verdict.verdict == VERDICT_STRONG_KEEP
    assert verdict.delta > 5.0


def test_evaluate_noise_floor_discard_on_regression():
    verdict = evaluate_noise_floor(
        baseline_samples=[10.0, 10.1, 9.9],
        candidate_samples=[5.0, 4.9, 5.1],
    )
    assert verdict.verdict == VERDICT_DISCARD


def test_evaluate_noise_floor_minimize_flag_flips_direction():
    verdict = evaluate_noise_floor(
        baseline_samples=[100.0, 101.0, 99.0, 100.0],
        candidate_samples=[80.0, 81.0, 79.0, 80.0],
        minimize=True,
    )
    assert verdict.verdict in (VERDICT_KEEP, VERDICT_STRONG_KEEP)


def test_evaluate_noise_floor_insufficient_data():
    verdict = evaluate_noise_floor([], [1.0])
    assert verdict.verdict == VERDICT_INSUFFICIENT


def test_compute_pareto_frontier_marks_dominated_points():
    points = [
        ("p1", {"speed": 10.0, "accuracy": 90.0}),
        ("p2", {"speed": 15.0, "accuracy": 95.0}),
        ("p3", {"speed": 5.0, "accuracy": 80.0}),
    ]
    records = compute_pareto_frontier(points)
    by_id = {r.proposal_id: r for r in records}
    assert by_id["p2"].on_frontier
    assert not by_id["p1"].on_frontier
    assert not by_id["p3"].on_frontier
    assert frontier_only(records) == [by_id["p2"]]


def test_compute_pareto_frontier_minimize_set():
    points = [
        ("p1", {"latency_ms": 10.0, "accuracy": 90.0}),
        ("p2", {"latency_ms": 5.0, "accuracy": 95.0}),
    ]
    records = compute_pareto_frontier(points, minimize=frozenset({"latency_ms"}))
    by_id = {r.proposal_id: r for r in records}
    assert by_id["p2"].on_frontier
    assert not by_id["p1"].on_frontier


def test_decide_next_run_recommends_survey_when_unvisited():
    ledger = [{"module": "a", "decision": "merge", "merged": True}]
    rec = decide_next_run(ledger, known_targets={"a", "b"})
    assert rec.kind == "Survey"
    assert rec.target_modules == ["b"]


def test_decide_next_run_recommends_hard_nut_on_rejects():
    ledger = [
        {"module": "a", "decision": "reject", "merged": False}
        for _ in range(5)
    ]
    rec = decide_next_run(ledger)
    assert rec.kind == "Hard-Nut"
    assert "a" in rec.target_modules


def test_decide_next_run_recommends_harvest_when_merges_dominate():
    ledger = [
        {"module": "a", "decision": "merge", "merged": True, "engine": "shell",
         "prompt_template": "p1"} for _ in range(4)
    ] + [
        {"module": "a", "decision": "merge", "merged": True, "engine": "codex",
         "prompt_template": "p2"} for _ in range(2)
    ]
    rec = decide_next_run(ledger)
    assert rec.kind == "Harvest"


def test_decide_next_run_recommends_engine_comparison_when_single_engine():
    ledger = [
        {"module": "a", "decision": "merge", "merged": True,
         "engine": "shell", "prompt_template": "p1"},
    ]
    rec = decide_next_run(ledger)
    assert rec.kind == "Engine-Comparison"


def test_decide_next_run_handles_empty_ledger():
    rec = decide_next_run([])
    assert rec.kind == "Research-Only"


def test_all_recommendation_kinds_are_in_spec():
    assert set(RUN_KINDS) >= {
        "Harvest", "Survey", "Hard-Nut", "Research-Only",
        "Prompt-Tuning", "Engine-Comparison",
    }


def test_build_engine_comparison_from_ledger():
    ledger = [
        {"engine": "shell", "decision": "merge", "merged": True, "compile_ok": True},
        {"engine": "shell", "decision": "reject", "merged": False, "compile_ok": False},
        {"engine": "codex", "decision": "merge", "merged": True, "compile_ok": True},
    ]
    summary = build_engine_comparison(ledger)
    assert summary["shell"]["attempts"] == 2
    assert summary["shell"]["merges"] == 1
    assert summary["shell"]["engine_errors"] == 1
    assert summary["codex"]["merge_rate"] == 1.0


def test_write_engine_comparison_writes_json(tmp_path: Path):
    ledger = [{"engine": "shell", "decision": "merge", "merged": True}]
    path = write_engine_comparison(ledger, tmp_path)
    payload = json.loads(path.read_text())
    assert "shell" in payload


def test_write_pareto_frontier_captures_relations(tmp_path: Path):
    records = compute_pareto_frontier([
        ("p1", {"a": 1.0}),
        ("p2", {"a": 2.0}),
    ])
    path = write_pareto_frontier(records, tmp_path)
    payload = json.loads(path.read_text())
    assert payload["frontier_ids"] == ["p2"]
    assert payload["total"] == 2


def test_write_recommended_next_run_emits_valid_yaml(tmp_path: Path):
    from code_covenant.analytics.recommendations import NextRunRecommendation

    rec = NextRunRecommendation(
        kind="Harvest",
        rationale="Wins are stacking up.",
        target_modules=["a", "b"],
    )
    path = write_recommended_next_run(rec, tmp_path)
    body = path.read_text()
    assert "kind: Harvest" in body
    assert "target_modules:" in body
    assert "- a" in body and "- b" in body


def test_write_noise_floor_report_lists_verdicts(tmp_path: Path):
    verdict = evaluate_noise_floor([1.0, 1.1], [1.5, 1.6])
    path = write_noise_floor_report({"speed": verdict}, tmp_path)
    payload = json.loads(path.read_text())
    assert "speed" in payload["verdicts"]
    assert payload["total"] == 1


def test_gate_populates_metric_after_from_benchmark(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_text(
        _cpc_block("demo.mod")
        + "def double(value: int) -> int:\n    return value * 2\n"
    )
    after = target.read_text().replace("return value * 2", "return value + value")
    bench_cmd = (
        f"{sys.executable} -c \"print('noise'); print('METRIC: speed_ms 42.0')\""
    )
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
        benchmark_command=bench_cmd,
        prediction_summary={"expected_delta": 5.0, "rationale": "eliminate multiplication"},
    )
    evaluate_proposal(config)
    entries = [
        json.loads(line) for line in (tmp_path / "ledger.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert entries[0]["metric_after"] == {"speed_ms": 42.0}
    assert entries[0]["prediction_summary"]["expected_delta"] == 5.0


def test_run_analytics_writes_four_artifacts(tmp_path: Path):
    ledger_path = tmp_path / "ledger.jsonl"
    for row in [
        {
            "proposal_id": "p1", "module": "a", "decision": "merge", "merged": True,
            "engine": "shell", "prompt_template": "t1", "compile_ok": True,
            "metric_after": {"speed": 10.0},
        },
        {
            "proposal_id": "p2", "module": "a", "decision": "merge", "merged": True,
            "engine": "shell", "prompt_template": "t1", "compile_ok": True,
            "metric_after": {"speed": 20.0},
        },
        {
            "proposal_id": "p3", "module": "b", "decision": "reject", "merged": False,
            "engine": "shell", "prompt_template": "t1", "compile_ok": False,
        },
    ]:
        append_ledger_entry(ledger_path, row)
    result = run_analytics(ledger_path, tmp_path / "out")
    assert result.engine_comparison_path.exists()
    assert result.pareto_frontier_path.exists()
    assert result.noise_floor_path.exists()
    assert result.recommended_next_run_path.exists()
    assert result.total_entries == 3


def test_cli_analytics_returns_zero_on_success(tmp_path: Path, capsys):
    ledger_path = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger_path,
        {"proposal_id": "p1", "module": "a", "decision": "merge", "merged": True,
         "engine": "shell", "prompt_template": "t1", "compile_ok": True},
    )
    exit_code = cli_main([str(ledger_path), "--output", str(tmp_path / "out")])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "next run:" in captured.out
    assert "pareto_frontier:" in captured.out


def test_cli_analytics_rejects_missing_ledger(tmp_path: Path, capsys):
    exit_code = cli_main([str(tmp_path / "nope.jsonl")])
    assert exit_code == 2
