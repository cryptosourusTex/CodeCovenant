"""Tests for the improvement-aware merge gate (Autoresearch ratchet)."""

from __future__ import annotations

import json
import shlex
from pathlib import Path

from code_covenant.gate.improvement import (
    evaluate_improvement,
    find_baseline_metrics,
)
from code_covenant.gate.ledger import append_ledger_entry
from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal


# ---------------------------------------------------------------------------
# evaluate_improvement
# ---------------------------------------------------------------------------


def test_first_merge_passes_when_baseline_is_none():
    verdict = evaluate_improvement(
        candidate_metrics={"loop_us": 100.0},
        baseline_metrics=None,
    )
    assert verdict.improved
    assert "first merge" in verdict.reason


def test_blocks_when_candidate_has_no_metrics():
    verdict = evaluate_improvement(
        candidate_metrics={},
        baseline_metrics={"loop_us": 100.0},
    )
    assert not verdict.improved
    assert "no metric_after" in verdict.reason


def test_first_baseline_still_requires_candidate_metrics():
    verdict = evaluate_improvement(candidate_metrics={}, baseline_metrics=None)

    assert not verdict.improved
    assert "no metric_after" in verdict.reason


def test_blocks_when_no_shared_metrics():
    verdict = evaluate_improvement(
        candidate_metrics={"throughput": 500.0},
        baseline_metrics={"loop_us": 100.0},
    )
    assert not verdict.improved
    assert "no shared metrics" in verdict.reason


def test_blocks_when_minimized_metric_regresses():
    verdict = evaluate_improvement(
        candidate_metrics={"loop_us": 120.0},  # got slower
        baseline_metrics={"loop_us": 100.0},
        minimize=frozenset({"loop_us"}),
    )
    assert not verdict.improved
    assert "regressed" in verdict.reason


def test_passes_when_minimized_metric_improves():
    verdict = evaluate_improvement(
        candidate_metrics={"loop_us": 80.0},  # faster
        baseline_metrics={"loop_us": 100.0},
        minimize=frozenset({"loop_us"}),
    )
    assert verdict.improved
    assert "Pareto improvement" in verdict.reason


def test_blocks_when_non_minimized_metric_regresses():
    verdict = evaluate_improvement(
        candidate_metrics={"throughput": 400.0},  # got slower
        baseline_metrics={"throughput": 500.0},
    )
    assert not verdict.improved


def test_passes_when_non_minimized_metric_improves():
    verdict = evaluate_improvement(
        candidate_metrics={"throughput": 600.0},
        baseline_metrics={"throughput": 500.0},
    )
    assert verdict.improved


def test_blocks_on_tie():
    verdict = evaluate_improvement(
        candidate_metrics={"loop_us": 100.0},
        baseline_metrics={"loop_us": 100.0},
        minimize=frozenset({"loop_us"}),
    )
    assert not verdict.improved
    assert "tied" in verdict.reason


def test_strict_pareto_passes_when_one_metric_better_others_tied():
    verdict = evaluate_improvement(
        candidate_metrics={"loop_us": 80.0, "alloc_count": 50.0},
        baseline_metrics={"loop_us": 100.0, "alloc_count": 50.0},
        minimize=frozenset({"loop_us", "alloc_count"}),
    )
    assert verdict.improved


def test_strict_pareto_blocks_when_one_metric_regresses_even_if_other_improves():
    verdict = evaluate_improvement(
        candidate_metrics={"loop_us": 80.0, "alloc_count": 200.0},
        baseline_metrics={"loop_us": 100.0, "alloc_count": 50.0},
        minimize=frozenset({"loop_us", "alloc_count"}),
    )
    assert not verdict.improved


def test_required_metrics_must_be_complete_even_for_first_baseline():
    verdict = evaluate_improvement(
        candidate_metrics={"source_bytes": 10.0},
        baseline_metrics=None,
        required_metrics=frozenset({"source_bytes", "branch_nodes"}),
    )
    assert not verdict.improved
    assert "missing required metrics" in verdict.reason


def test_required_metrics_reject_non_finite_values():
    verdict = evaluate_improvement(
        candidate_metrics={"source_bytes": float("nan")},
        baseline_metrics=None,
        required_metrics=frozenset({"source_bytes"}),
    )
    assert not verdict.improved
    assert "non-finite" in verdict.reason


def test_required_metrics_reject_incomplete_historical_baseline():
    verdict = evaluate_improvement(
        candidate_metrics={"source_bytes": 9.0, "branch_nodes": 0.0},
        baseline_metrics={"source_bytes": 10.0},
        required_metrics=frozenset({"source_bytes", "branch_nodes"}),
        minimize=frozenset({"source_bytes", "branch_nodes"}),
    )
    assert not verdict.improved
    assert "baseline missing required metrics" in verdict.reason


# ---------------------------------------------------------------------------
# find_baseline_metrics
# ---------------------------------------------------------------------------


def test_find_baseline_metrics_returns_none_when_ledger_missing(tmp_path: Path):
    assert find_baseline_metrics(tmp_path / "missing.jsonl", "demo.mod") is None


def test_find_baseline_metrics_returns_none_when_no_merges_for_module(tmp_path: Path):
    ledger = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger,
        {
            "module": "demo.other",
            "merged": True,
            "metric_after": {"x": 1.0},
            "timestamp": "t1",
        },
    )
    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": False,
            "metric_after": {"x": 2.0},
            "timestamp": "t2",
        },
    )
    assert find_baseline_metrics(ledger, "demo.mod") is None


def test_find_baseline_metrics_picks_most_recent_merged_for_module(tmp_path: Path):
    ledger = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"loop_us": 100.0},
            "timestamp": "2026-01-01T00:00:00",
        },
    )
    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": False,
            "metric_after": {"loop_us": 50.0},
            "timestamp": "2026-02-01T00:00:00",
        },
    )
    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"loop_us": 75.0},
            "timestamp": "2026-03-01T00:00:00",
        },
    )
    baseline = find_baseline_metrics(ledger, "demo.mod")
    assert baseline == {"loop_us": 75.0}


def test_find_baseline_metrics_supports_dedicated_field_with_legacy_fallback(
    tmp_path: Path,
):
    ledger = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"cost": 2.0},
            "timestamp": "t1",
        },
    )
    assert find_baseline_metrics(
        ledger,
        "demo.mod",
        metric_field="benchmark_metric_after",
        fallback_field="metric_after",
    ) == {"cost": 2.0}

    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"source_bytes": 10.0},
            "benchmark_metric_after": {"cost": 1.0},
            "timestamp": "t2",
        },
    )
    assert find_baseline_metrics(
        ledger,
        "demo.mod",
        metric_field="benchmark_metric_after",
        fallback_field="metric_after",
    ) == {"cost": 1.0}

    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"source_bytes": 9.0},
            "timestamp": "t3",
        },
    )
    assert find_baseline_metrics(
        ledger,
        "demo.mod",
        metric_field="benchmark_metric_after",
        fallback_field="metric_after",
    ) == {"cost": 1.0}


def test_find_baseline_metrics_filters_non_numeric(tmp_path: Path):
    ledger = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"loop_us": 100.0, "tag": "foo"},
            "timestamp": "t1",
        },
    )
    baseline = find_baseline_metrics(ledger, "demo.mod")
    assert baseline == {"loop_us": 100.0}


def test_find_baseline_metrics_tolerates_malformed_lines(tmp_path: Path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(
        "{ broken json\n"
        "\n"
        '{"module": "demo.mod", "merged": true, "metric_after": {"loop_us": 50.0}, "timestamp": "t1"}\n'
    )
    assert find_baseline_metrics(ledger, "demo.mod") == {"loop_us": 50.0}


# ---------------------------------------------------------------------------
# Gate pipeline integration
# ---------------------------------------------------------------------------


def _cpc_block(module: str = "demo.mod") -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo.                                          ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise.                                          ║
# ║ invariants:                                                  ║
# ║   - Deterministic.                                           ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change signature.                                 ║
# ║ optimization_targets:                                        ║
# ║   - [speed] lower latency                                    ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""
'''


def _make_target(tmp_path: Path) -> Path:
    target = tmp_path / "target.py"
    target.write_text(_cpc_block() + "def double(v):\n    return v * 2\n")
    return target


def test_pipeline_first_merge_passes_with_improvement_gate(tmp_path: Path):
    """No prior baseline -> first merge passes through."""
    target = _make_target(tmp_path)
    after = target.read_text().replace("v * 2", "v + v")
    bench = "python3 -c \"print('METRIC: loop_us 100.0')\""
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
        benchmark_command=bench,
        require_metric_improvement=True,
        minimize_metrics=frozenset({"loop_us"}),
    )
    result = evaluate_proposal(config)
    assert result.decision == "merge"


def test_pipeline_demotes_to_review_when_metric_regresses(tmp_path: Path):
    """Prior baseline merged at loop_us=50; candidate at loop_us=120 -> review."""
    target = _make_target(tmp_path)
    ledger_path = tmp_path / "ledger.jsonl"
    # Seed a prior merged entry.
    append_ledger_entry(
        ledger_path,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"loop_us": 50.0},
            "timestamp": "2026-01-01T00:00:00",
        },
    )
    after = target.read_text().replace("v * 2", "v + v")
    bench = "python3 -c \"print('METRIC: loop_us 120.0')\""
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=ledger_path,
        merge_mode="auto",
        benchmark_command=bench,
        require_metric_improvement=True,
        minimize_metrics=frozenset({"loop_us"}),
    )
    result = evaluate_proposal(config)
    assert result.decision == "review"
    assert "improvement gate" in result.reason
    assert "regressed" in result.reason


def test_pipeline_merges_when_metric_improves(tmp_path: Path):
    """Prior baseline at loop_us=100; candidate at loop_us=50 -> merge."""
    target = _make_target(tmp_path)
    ledger_path = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger_path,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"loop_us": 100.0},
            "timestamp": "2026-01-01T00:00:00",
        },
    )
    after = target.read_text().replace("v * 2", "v + v")
    bench = "python3 -c \"print('METRIC: loop_us 50.0')\""
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=ledger_path,
        merge_mode="auto",
        benchmark_command=bench,
        require_metric_improvement=True,
        minimize_metrics=frozenset({"loop_us"}),
    )
    result = evaluate_proposal(config)
    assert result.decision == "merge"


def test_pipeline_demotes_when_no_metric_after(tmp_path: Path):
    """No benchmark configured but improvement required -> review."""
    target = _make_target(tmp_path)
    ledger_path = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger_path,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"loop_us": 100.0},
            "timestamp": "2026-01-01T00:00:00",
        },
    )
    after = target.read_text().replace("v * 2", "v + v")
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=ledger_path,
        merge_mode="auto",
        require_metric_improvement=True,
        minimize_metrics=frozenset({"loop_us"}),
    )
    result = evaluate_proposal(config)
    assert result.decision == "review"
    assert "no metric_after" in result.reason


def test_pipeline_unaffected_when_improvement_gate_off(tmp_path: Path):
    """Without --require-improvement, regression still merges (existing behavior)."""
    target = _make_target(tmp_path)
    ledger_path = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger_path,
        {
            "module": "demo.mod",
            "merged": True,
            "metric_after": {"loop_us": 50.0},
            "timestamp": "2026-01-01T00:00:00",
        },
    )
    after = target.read_text().replace("v * 2", "v + v")
    bench = "python3 -c \"print('METRIC: loop_us 120.0')\""
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=ledger_path,
        merge_mode="auto",
        benchmark_command=bench,
    )
    result = evaluate_proposal(config)
    assert result.decision == "merge"


# ---------------------------------------------------------------------------
# Iterate CLI integration
# ---------------------------------------------------------------------------


def test_iterate_cli_accepts_require_improvement_flag(tmp_path: Path, capsys):
    """Smoke test that the iterate CLI accepts the new flags and runs."""
    import sys

    from code_covenant.tools.iterate import main as iterate_main

    target = _make_target(tmp_path)
    optimizer = tmp_path / "opt.py"
    optimizer.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "a = p.parse_args()\n"
        "src = pathlib.Path(a.before).read_text().replace('v * 2', 'v + v')\n"
        "pathlib.Path(a.after).write_text(src)\n"
    )
    python = shlex.quote(sys.executable)
    bench = f"{python} -c \"print('METRIC: loop_us 99.0')\""
    exit_code = iterate_main(
        [
            str(target),
            "--engine",
            "shell",
            "--engine-command",
            f"{python} {optimizer} --before {{before}} --after {{after}}",
            "--proposals-dir",
            str(tmp_path / "proposals"),
            "--ledger",
            str(tmp_path / "ledger.jsonl"),
            "--max-attempts",
            "1",
            "--merge-mode",
            "auto",
            "--benchmark-command",
            bench,
            "--require-improvement",
            "--minimize",
            "loop_us",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 0, captured.err
    # First merge with no baseline passes through.
    entries = [
        json.loads(line)
        for line in (tmp_path / "ledger.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert entries[0]["decision"] == "merge"
    assert entries[0]["metric_after"] == {"loop_us": 99.0}
