"""End-to-end tests for the portfolio runner."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

from code_covenant.gate.ledger import append_ledger_entry, read_ledger
from code_covenant.piranha.policy import UtilityPolicy
from code_covenant.piranha.utility_engine import UtilityMutationEngine
from code_covenant.portfolio.engines import EngineContext, ScriptedEngine, ShellEngine
from code_covenant.portfolio.inventory import load_targets
from code_covenant.portfolio.runner import (
    PortfolioConfig,
    _feedback_for_target,
    run_portfolio,
)
from code_covenant.portfolio.scope import ScopeFilter
from code_covenant.tools.portfolio import main as cli_main


def _cpc_block(module: str, *, risk: str = "low") -> str:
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
# ║   - [clarity] keep it small                                  ║
# ║                                                              ║
# ║ risk_level:   {risk:<48.48s} ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""
'''


def _seed_project(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    source.mkdir()
    (source / "alpha.py").write_text(
        _cpc_block("demo.alpha") + "def double(value: int) -> int:\n    return value * 2\n"
    )
    (source / "beta.py").write_text(
        _cpc_block("demo.beta") + "def double(value: int) -> int:\n    return value * 2\n"
    )
    return source


def _write_optimizer(tmp_path: Path) -> Path:
    script = tmp_path / "optimizer.py"
    script.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "args = p.parse_args()\n"
        "src = pathlib.Path(args.before).read_text()\n"
        "src = src.replace('return value * 2', 'return value + value')\n"
        "pathlib.Path(args.after).write_text(src)\n"
    )
    return script


def _config(tmp_path: Path, **overrides) -> PortfolioConfig:
    source = _seed_project(tmp_path)
    optimizer = _write_optimizer(tmp_path)
    engine = ShellEngine(
        command_template=(f"{sys.executable} {optimizer} --before {{before}} --after {{after}}")
    )
    defaults = dict(
        source_root=source,
        output_dir=tmp_path / "portfolio_out",
        proposals_dir=tmp_path / "portfolio_out" / "proposals",
        ledger_path=tmp_path / "portfolio_out" / "ledger.jsonl",
        engine=engine,
        duration_s=30.0,
        max_attempts=4,
        merge_mode="auto",
    )
    defaults.update(overrides)
    return PortfolioConfig(**defaults)


def test_runner_visits_every_target_before_revisiting(tmp_path: Path):
    config = _config(tmp_path)
    result = run_portfolio(config)
    visited = {a.target_module for a in result.attempts}
    assert visited == {"demo.alpha", "demo.beta"}
    assert len(result.attempts) >= 2


def test_runner_merges_clean_proposals_under_auto(tmp_path: Path):
    config = _config(tmp_path, max_attempts=2)
    result = run_portfolio(config)
    decisions = [a.decision for a in result.attempts]
    assert "merge" in decisions


def test_runner_utility_policy_confinement_cannot_be_disabled(tmp_path: Path, monkeypatch):
    source = _seed_project(tmp_path)
    contexts = []
    proposal_configs = []

    def _propose(ctx):
        contexts.append(ctx)
        return ctx.before_source

    def _evaluate(proposal_config):
        proposal_configs.append(proposal_config)
        return SimpleNamespace(
            proposal_id="captured-proposal",
            decision="review",
            reason="captured",
            risk_grade="low",
            metrics={},
            constraint_grades=[],
        )

    monkeypatch.setattr("code_covenant.portfolio.runner.evaluate_proposal", _evaluate)
    config = PortfolioConfig(
        source_root=source,
        output_dir=tmp_path / "out",
        proposals_dir=tmp_path / "out" / "proposals",
        ledger_path=tmp_path / "out" / "ledger.jsonl",
        engine=ScriptedEngine(_propose),
        max_attempts=1,
        utility_policy=UtilityPolicy(require_process_confinement=True),
        require_process_confinement=False,
    )

    run_portfolio(config)

    assert contexts[0].require_confinement is True
    assert proposal_configs[0].require_process_confinement is True


def test_feedback_keeps_all_seen_hashes_beyond_rich_limit(tmp_path: Path):
    source = _cpc_block("demo.many") + "\n".join(
        f"def check_{index}(value: object) -> bool:\n"
        "    if value:\n"
        "        return True\n"
        "    return False\n"
        for index in range(22)
    )
    target = tmp_path / "many.py"
    target.write_text(source, encoding="utf-8")
    context = EngineContext(
        target_path=target,
        before_source=source,
        cpc={"module": "demo.many"},
        program="simplify all branches",
        workdir=tmp_path / "work",
    )
    engine = UtilityMutationEngine()
    candidates = engine.candidates(context)
    assert len(candidates) == 22

    ledger_path = tmp_path / "ledger.jsonl"
    for index, candidate in enumerate(candidates[:21]):
        append_ledger_entry(
            ledger_path,
            {
                "module": "demo.many",
                "proposal_id": f"proposal-{index:02d}",
                "decision": "reject",
                "reason": "behavior oracle rejected candidate",
                "mutation": {
                    "candidate_hash": candidate.candidate_hash,
                    "source_hash": candidate.source_hash,
                },
            },
        )

    feedback = _feedback_for_target(
        ledger_path,
        "demo.many",
        source_hash=candidates[0].source_hash,
    )
    rich_feedback = [item for item in feedback if item.get("proposal_id")]
    seen_summary = next(
        item for item in feedback if item.get("feedback_kind") == "seen-candidate-hashes"
    )
    context.feedback = feedback
    result = engine.propose(context)

    assert len(rich_feedback) == 20
    assert set(seen_summary["seen_candidate_hashes"]) == {
        candidate.candidate_hash for candidate in candidates[:21]
    }
    assert result.ok, result.error
    assert result.extra["candidate_hash"] == candidates[21].candidate_hash


def test_runner_writes_three_artifacts(tmp_path: Path):
    config = _config(tmp_path, max_attempts=2)
    result = run_portfolio(config)
    assert result.brief_path and result.brief_path.exists()
    assert result.heatmap_path and result.heatmap_path.exists()
    assert result.analytics_path and result.analytics_path.exists()


def test_runner_stops_at_max_attempts(tmp_path: Path):
    config = _config(tmp_path, max_attempts=1, duration_s=30.0)
    result = run_portfolio(config)
    assert len(result.attempts) == 1


def test_runner_stops_at_duration(tmp_path: Path):
    config = _config(tmp_path, max_attempts=100, duration_s=0.05)
    result = run_portfolio(config)
    assert result.duration_s < 5.0
    assert len(result.attempts) <= 3


def test_runner_records_engine_failures_as_dimension(tmp_path: Path):
    _seed_project(tmp_path)
    engine = ShellEngine(command_template=f'{sys.executable} -c "import sys; sys.exit(1)"')
    config = PortfolioConfig(
        source_root=tmp_path / "source",
        output_dir=tmp_path / "out",
        proposals_dir=tmp_path / "out" / "proposals",
        ledger_path=tmp_path / "out" / "ledger.jsonl",
        engine=engine,
        duration_s=30.0,
        max_attempts=2,
        merge_mode="auto",
    )
    result = run_portfolio(config)
    assert all(not a.engine_ok for a in result.attempts)
    dims_flat = [d for a in result.attempts for d in a.failure_dimensions]
    assert "engine_error" in dims_flat


def test_runner_handles_no_targets(tmp_path: Path):
    empty_source = tmp_path / "empty"
    empty_source.mkdir()
    engine = ShellEngine(command_template="echo hi")
    config = PortfolioConfig(
        source_root=empty_source,
        output_dir=tmp_path / "out",
        proposals_dir=tmp_path / "out" / "proposals",
        ledger_path=tmp_path / "out" / "ledger.jsonl",
        engine=engine,
    )
    result = run_portfolio(config)
    assert result.attempts == []
    assert result.brief_path is not None
    assert result.brief_path.exists()


def test_runner_ledger_records_every_attempt(tmp_path: Path):
    config = _config(tmp_path, max_attempts=3)
    result = run_portfolio(config)
    ledger = read_ledger(config.ledger_path)
    assert len(ledger) == len(result.attempts)


def test_runner_respects_scope_filter(tmp_path: Path):
    config = _config(
        tmp_path,
        max_attempts=4,
        scope=ScopeFilter(modules=["demo.alpha"]),
    )
    result = run_portfolio(config)
    assert all(a.target_module == "demo.alpha" for a in result.attempts)


def test_heatmap_json_shape_is_stable(tmp_path: Path):
    config = _config(tmp_path, max_attempts=2)
    result = run_portfolio(config)
    heatmap = json.loads(result.heatmap_path.read_text())
    for key in ("dimensions_total", "per_target", "per_engine", "targets_known"):
        assert key in heatmap


def test_cli_portfolio_main_runs_and_exits_zero(tmp_path: Path, capsys):
    source = _seed_project(tmp_path)
    optimizer = _write_optimizer(tmp_path)
    exit_code = cli_main(
        [
            str(source),
            "--output",
            str(tmp_path / "out"),
            "--engine",
            "shell",
            "--engine-command",
            f"{sys.executable} {optimizer} --before {{before}} --after {{after}}",
            "--duration",
            "30",
            "--max-attempts",
            "2",
            "--merge-mode",
            "auto",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "brief:" in captured.out


def test_cli_rejects_unknown_source(tmp_path: Path, capsys):
    exit_code = cli_main(
        [
            str(tmp_path / "nowhere"),
            "--engine",
            "shell",
            "--engine-command",
            "echo hi",
        ]
    )
    assert exit_code == 2


def test_loader_finds_seeded_targets(tmp_path: Path):
    source = _seed_project(tmp_path)
    targets = load_targets(source)
    modules = sorted(t.module for t in targets)
    assert modules == ["demo.alpha", "demo.beta"]
