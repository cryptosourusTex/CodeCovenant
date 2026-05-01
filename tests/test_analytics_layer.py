"""Tests for the analytics-layer retrofit: expanded ledger, benchmark history, enriched brief."""

from __future__ import annotations

import sys
from pathlib import Path

from code_covenant.gate.history import (
    COLUMNS,
    append_benchmark_row,
    read_benchmark_history,
)
from code_covenant.gate.ledger import read_ledger
from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.iterate.runner import IterationConfig, run_iteration
from code_covenant.portfolio.brief_markdown import build_brief_markdown
from code_covenant.portfolio.engines import ScriptedEngine, ShellEngine
from code_covenant.portfolio.inventory import TargetRecord
from code_covenant.portfolio.runner import PortfolioConfig, run_portfolio


def _cpc_block(module: str = "demo.mod") -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Transform value by doubling.                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on int input.                             ║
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
# ║   - [clarity] keep it concise                                ║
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


def _target(tmp_path: Path, module: str = "demo.mod") -> Path:
    target = tmp_path / f"{module.replace('.', '_')}.py"
    target.write_text(
        _cpc_block(module)
        + "def double(value: int) -> int:\n    return value * 2\n"
    )
    return target


def test_benchmark_history_writes_header_and_rows(tmp_path: Path):
    path = tmp_path / "nested" / "benchmark_history.tsv"
    append_benchmark_row(path, {
        "timestamp": "2026-04-24T00:00:00Z",
        "run_id": "run-1",
        "iteration_id": 1,
        "proposal_id": "p1",
        "module": "demo.mod",
        "target": "/tmp/a.py",
        "benchmark_ok": True,
        "exit_code": 0,
        "duration_s": 0.12,
        "error": "",
        "stdout_tail": "bench ran",
    })
    append_benchmark_row(path, {
        "timestamp": "2026-04-24T00:00:01Z",
        "run_id": "run-1",
        "iteration_id": 2,
        "proposal_id": "p2",
        "module": "demo.mod",
        "target": "/tmp/a.py",
        "benchmark_ok": False,
        "exit_code": 3,
        "duration_s": 0.45,
        "error": "timeout",
        "stdout_tail": "",
    })
    body = path.read_text(encoding="utf-8").splitlines()
    assert body[0].split("\t") == list(COLUMNS)
    rows = read_benchmark_history(path)
    assert len(rows) == 2
    assert rows[0]["proposal_id"] == "p1"
    assert rows[0]["benchmark_ok"] == "true"
    assert rows[1]["error"] == "timeout"


def test_benchmark_history_escapes_tabs_and_newlines(tmp_path: Path):
    path = tmp_path / "history.tsv"
    append_benchmark_row(path, {
        "timestamp": "t",
        "run_id": "r",
        "iteration_id": 1,
        "proposal_id": "p",
        "module": "m",
        "target": "/tmp/x.py",
        "benchmark_ok": True,
        "exit_code": 0,
        "duration_s": 0.1,
        "error": "",
        "stdout_tail": "line1\tline2\nline3",
    })
    text = path.read_text()
    assert "\tline2 line3" in text or "line1 line2 line3" in text


def test_purpose_verb_skips_leading_articles_and_be_forms():
    """`The context hint can ...` -> 'context', not 'the'.
    `This module is ...` -> 'module', not 'this'.
    Real-world surfacing: jinja2 optimizer.py docstring starts with 'The'.
    """
    from code_covenant.gate.reports import _purpose_verb

    cases = [
        ("The context hint can be used.", "context"),
        ("A simple wrapper.", "simple"),
        ("An inspector for routes.", "inspector"),
        ("This module is responsible for X.", "module"),
        ("These functions transform input.", "functions"),
        ("It validates user data.", "validates"),
        ("Compute double of an int.", "compute"),
        ("Render the template.", "render"),
    ]
    for purpose, expected in cases:
        verb = _purpose_verb({"purpose": purpose})
        assert verb == expected, f"{purpose!r} -> {verb!r}, expected {expected!r}"


def test_purpose_verb_handles_only_stop_words_and_non_strings():
    from code_covenant.gate.reports import _purpose_verb

    assert _purpose_verb({"purpose": "the the the"}) is None
    assert _purpose_verb({"purpose": ""}) is None
    assert _purpose_verb({"purpose": None}) is None
    assert _purpose_verb({}) is None


def test_ledger_entry_has_analytics_fields(tmp_path: Path):
    target = _target(tmp_path)
    after = target.read_text().replace("return value * 2", "return value + value")
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
        run_id="run-x",
        iteration_id=7,
        parent_proposal_id="parent-p1",
        engine_name="scripted-test",
        prompt_template="tmpl-hash",
    )
    evaluate_proposal(config)
    entries = read_ledger(config.ledger_path)
    assert len(entries) == 1
    entry = entries[0]
    for field in (
        "run_id", "iteration_id", "parent_proposal_id", "engine", "prompt_template",
        "purpose_verb", "optimization_target", "optimization_dimension",
        "language", "authority", "section_size", "result", "rollback_checkpoint",
        "cpc_id", "file", "compile_passed", "tests_passed", "constraint_grade",
        "metric_before", "metric_after", "metric_delta",
        "noise_floor_verdict", "pareto_verdict",
        "prediction_summary", "attribution_summary",
    ):
        assert field in entry, f"missing ledger field: {field}"
    assert entry["run_id"] == "run-x"
    assert entry["iteration_id"] == 7
    assert entry["parent_proposal_id"] == "parent-p1"
    assert entry["engine"] == "scripted-test"
    assert entry["prompt_template"] == "tmpl-hash"
    assert entry["purpose_verb"] == "transform"
    assert entry["language"] == "python"
    assert entry["authority"] == "draft"
    assert entry["section_size"] and entry["section_size"] > 0
    assert entry["result"] == "accepted"
    assert entry["rollback_checkpoint"].endswith("before.py")
    assert set(entry["optimization_dimension"]) == {"clarity", "speed"}


def test_ledger_result_labels_map_to_decision(tmp_path: Path):
    target = _target(tmp_path)
    after = target.read_text() + "def broken(:\n    pass\n"
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
    )
    evaluate_proposal(config)
    entry = read_ledger(config.ledger_path)[0]
    assert entry["result"] == "rejected"
    assert entry["failure_reason"]


def test_ledger_constraint_grade_aggregate(tmp_path: Path):
    target = _target(tmp_path)
    after = target.read_text().replace("return value * 2", "return value + value")
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
    )
    evaluate_proposal(config)
    entry = read_ledger(config.ledger_path)[0]
    assert entry["constraint_grade"] == "PASS"
    assert entry["constraint_grades"] == ["PASS"]


def test_iterate_threads_run_id_and_lineage(tmp_path: Path):
    target = _target(tmp_path)
    engine = ScriptedEngine(
        fn=lambda ctx: ctx.before_source,
        name="scripted-noop",
        prompt_label="noop-v1",
    )
    config = IterationConfig(
        target_path=target,
        engine=engine,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        max_attempts=3,
        merge_mode="review",
        stop_on_merge=False,
    )
    result = run_iteration(config)
    assert config.run_id is not None
    entries = read_ledger(config.ledger_path)
    assert len(entries) >= 2
    assert all(e["run_id"] == config.run_id for e in entries)
    assert entries[0]["parent_proposal_id"] is None
    assert entries[1]["parent_proposal_id"] == entries[0]["proposal_id"]
    assert all(e["engine"] == "scripted-noop" for e in entries)
    assert all(e["prompt_template"] == "noop-v1" for e in entries)
    iteration_ids = [e["iteration_id"] for e in entries]
    assert iteration_ids == sorted(iteration_ids)
    _ = result  # touch for lint


def test_portfolio_writes_benchmark_history(tmp_path: Path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "a.py").write_text(
        _cpc_block("demo.a")
        + "def double(value: int) -> int:\n    return value * 2\n"
    )
    optimizer = tmp_path / "opt.py"
    optimizer.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "a = p.parse_args()\n"
        "pathlib.Path(a.after).write_text(pathlib.Path(a.before).read_text())\n"
    )
    engine = ShellEngine(
        command_template=(
            f"{sys.executable} {optimizer} --before {{before}} --after {{after}}"
        )
    )
    config = PortfolioConfig(
        source_root=source,
        output_dir=tmp_path / "out",
        proposals_dir=tmp_path / "out" / "proposals",
        ledger_path=tmp_path / "out" / "ledger.jsonl",
        engine=engine,
        duration_s=30.0,
        max_attempts=2,
        merge_mode="review",
        benchmark_command=f"{sys.executable} -c \"print('bench')\"",
    )
    run_portfolio(config)
    history_path = config.output_dir / "benchmark_history.tsv"
    assert history_path.exists()
    rows = read_benchmark_history(history_path)
    assert len(rows) >= 1
    assert all(row["run_id"] for row in rows)
    entries = read_ledger(config.ledger_path)
    assert entries and all(e.get("run_id") for e in entries)


def test_portfolio_ledger_records_engine_and_prompt(tmp_path: Path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "a.py").write_text(_cpc_block("demo.a") + "def a(): return 1\n")
    (source / "b.py").write_text(_cpc_block("demo.b") + "def b(): return 1\n")
    optimizer = tmp_path / "opt.py"
    optimizer.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "a = p.parse_args()\n"
        "pathlib.Path(a.after).write_text(pathlib.Path(a.before).read_text())\n"
    )
    engine = ShellEngine(
        command_template=(
            f"{sys.executable} {optimizer} --before {{before}} --after {{after}}"
        )
    )
    config = PortfolioConfig(
        source_root=source,
        output_dir=tmp_path / "out",
        proposals_dir=tmp_path / "out" / "proposals",
        ledger_path=tmp_path / "out" / "ledger.jsonl",
        engine=engine,
        duration_s=30.0,
        max_attempts=2,
        merge_mode="review",
    )
    run_portfolio(config)
    entries = read_ledger(config.ledger_path)
    assert entries
    assert all(e["engine"] == "shell" for e in entries)
    assert all(e["prompt_template"] for e in entries)


def _target_record(module: str) -> TargetRecord:
    return TargetRecord(
        module=module,
        file_path=Path(f"/tmp/{module}.py"),
        cpc={"module": module, "risk_level": "low"},
    )


def _attempt(
    module: str,
    decision: str | None,
    *,
    engine: str = "shell",
    dims: list[str] | None = None,
) -> dict:
    return {
        "attempt_index": 0,
        "timestamp": "2026-04-24T00:00:00Z",
        "target_module": module,
        "engine": engine,
        "prompt_id": "p1",
        "engine_ok": True,
        "engine_error": "",
        "decision": decision,
        "reason": "",
        "risk": "low",
        "constraint_grades": ["PASS"],
        "failure_dimensions": dims or [],
        "duration_s": 0.1,
    }


def test_brief_markdown_includes_new_sections(tmp_path: Path):
    targets = [_target_record("demo.a"), _target_record("demo.b"), _target_record("demo.c")]
    attempts = [
        _attempt("demo.a", "merge"),
        _attempt("demo.b", "reject", dims=["compile_fail"]),
        _attempt("demo.b", "reject", dims=["compile_fail"]),
        _attempt("demo.b", "reject", dims=["constraint_drop"]),
    ]
    from code_covenant.portfolio.brief import (
        _build_heatmap,
        _build_prompt_analytics,
    )

    heatmap = _build_heatmap(targets, attempts)
    analytics = _build_prompt_analytics(attempts)
    brief = build_brief_markdown(
        targets, attempts, heatmap, analytics,
        started_at="t0", ended_at="t1", duration_s=1.0,
    )
    assert "## Engine comparison" in brief
    assert "## Hard-nut candidates" in brief
    assert "demo.b" in brief
    assert "## Contract and test weaknesses" in brief
    assert "## Recommended next run" in brief


def test_brief_next_run_survey_when_unvisited(tmp_path: Path):
    targets = [_target_record("demo.a"), _target_record("demo.unvisited")]
    attempts = [_attempt("demo.a", "merge")]
    from code_covenant.portfolio.brief import (
        _build_heatmap,
        _build_prompt_analytics,
    )

    heatmap = _build_heatmap(targets, attempts)
    analytics = _build_prompt_analytics(attempts)
    brief = build_brief_markdown(
        targets, attempts, heatmap, analytics,
        started_at="t0", ended_at="t1", duration_s=1.0,
    )
    assert "Survey Run" in brief


def test_brief_next_run_hard_nut_when_rejects_dominate(tmp_path: Path):
    targets = [_target_record("demo.a")]
    attempts = [
        _attempt("demo.a", "reject", dims=["compile_fail"]) for _ in range(4)
    ]
    from code_covenant.portfolio.brief import (
        _build_heatmap,
        _build_prompt_analytics,
    )

    heatmap = _build_heatmap(targets, attempts)
    analytics = _build_prompt_analytics(attempts)
    brief = build_brief_markdown(
        targets, attempts, heatmap, analytics,
        started_at="t0", ended_at="t1", duration_s=1.0,
    )
    assert "Hard-Nut Run" in brief
