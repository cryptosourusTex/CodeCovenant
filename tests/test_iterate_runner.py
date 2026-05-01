"""End-to-end tests for the single-target iterative runner and ScriptedEngine."""

from __future__ import annotations

import sys
from pathlib import Path

from code_covenant.gate.ledger import read_ledger
from code_covenant.gate.pipeline import rollback_proposal
from code_covenant.iterate.runner import IterationConfig, run_iteration
from code_covenant.portfolio.engines import (
    EngineContext,
    ScriptedEngine,
    ShellEngine,
)
from code_covenant.tools.iterate import main as cli_main


def _cpc_src(module: str, risk: str = "low") -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo.                                          ║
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
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""
'''


def _target(tmp_path: Path) -> Path:
    target = tmp_path / "target.py"
    target.write_text(
        _cpc_src("demo.target")
        + "def double(value: int) -> int:\n    return value * 2\n"
    )
    return target


def _make_replacer(pattern: str, replacement: str) -> ScriptedEngine:
    def fn(ctx: EngineContext) -> str:
        return ctx.before_source.replace(pattern, replacement)

    return ScriptedEngine(fn=fn, name="scripted-replacer", prompt_label="replacer-v1")


def _config(tmp_path: Path, engine, **overrides) -> IterationConfig:
    target = overrides.pop("target", None) or _target(tmp_path)
    defaults = dict(
        target_path=target,
        engine=engine,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        max_attempts=5,
        duration_s=30.0,
        merge_mode="auto",
    )
    defaults.update(overrides)
    return IterationConfig(**defaults)


def test_scripted_engine_happy_path(tmp_path: Path):
    engine = _make_replacer("return value * 2", "return value + value")
    ctx = EngineContext(
        target_path=tmp_path / "x.py",
        before_source="return value * 2\n",
        cpc={},
        program="",
        workdir=tmp_path / "work",
    )
    result = engine.propose(ctx)
    assert result.ok
    assert result.after_source is not None
    assert "value + value" in result.after_source


def test_scripted_engine_error_on_exception(tmp_path: Path):
    def boom(_ctx):
        raise RuntimeError("explicit failure")

    engine = ScriptedEngine(fn=boom, name="raiser")
    ctx = EngineContext(
        target_path=tmp_path / "x.py",
        before_source="x = 1\n",
        cpc={},
        program="",
        workdir=tmp_path / "work",
    )
    result = engine.propose(ctx)
    assert not result.ok
    assert "explicit failure" in result.error


def test_scripted_engine_rejects_non_string_output(tmp_path: Path):
    engine = ScriptedEngine(fn=lambda ctx: None, name="noop")
    ctx = EngineContext(
        target_path=tmp_path / "x.py",
        before_source="x = 1\n",
        cpc={},
        program="",
        workdir=tmp_path / "work",
    )
    result = engine.propose(ctx)
    assert not result.ok
    assert "non-string" in result.error


def test_iteration_stops_on_first_merge(tmp_path: Path):
    engine = _make_replacer("return value * 2", "return value + value")
    config = _config(tmp_path, engine, max_attempts=10, merge_mode="auto")
    result = run_iteration(config)
    assert result.stopped_reason == "merge"
    assert result.merged_any
    assert len(result.attempts) == 1


def test_iteration_runs_max_attempts_when_not_stopping(tmp_path: Path):
    engine = _make_replacer("return value * 2", "return value + value")
    config = _config(
        tmp_path, engine, max_attempts=3, merge_mode="review", stop_on_merge=True
    )
    result = run_iteration(config)
    # review mode never merges; loop runs until max_attempts
    assert result.stopped_reason == "max_attempts"
    assert len(result.attempts) == 3
    assert not result.merged_any


def test_iteration_stops_at_duration(tmp_path: Path):
    engine = _make_replacer("return value * 2", "return value + value")
    config = _config(
        tmp_path, engine, max_attempts=1000, duration_s=0.05, merge_mode="review"
    )
    result = run_iteration(config)
    assert result.stopped_reason in ("duration", "max_attempts")
    assert result.duration_s < 5.0


def test_iteration_preserves_ledger_across_attempts(tmp_path: Path):
    engine = _make_replacer("return value * 2", "return value + value")
    config = _config(
        tmp_path, engine, max_attempts=3, merge_mode="review", stop_on_merge=True
    )
    result = run_iteration(config)
    ledger = read_ledger(config.ledger_path)
    assert len(ledger) == len(result.attempts)
    assert all("proposal_id" in entry for entry in ledger)


def test_iteration_rollback_restores_target(tmp_path: Path):
    target = _target(tmp_path)
    original_bytes = target.read_bytes()
    engine = _make_replacer("return value * 2", "return value + value")
    config = _config(
        tmp_path, engine, max_attempts=1, merge_mode="auto", target=target
    )
    result = run_iteration(config)
    assert result.merged_any is True
    assert target.read_bytes() != original_bytes
    first = result.attempts[0]
    rollback_proposal(
        config.proposals_dir, result.module, first.proposal_id, target
    )
    assert target.read_bytes() == original_bytes


def test_iteration_records_engine_failures_as_non_ok_attempts(tmp_path: Path):
    def always_raises(_ctx):
        raise RuntimeError("nope")

    engine = ScriptedEngine(fn=always_raises, name="raiser")
    config = _config(
        tmp_path, engine, max_attempts=2, merge_mode="auto"
    )
    result = run_iteration(config)
    assert len(result.attempts) == 2
    assert all(not a.engine_ok for a in result.attempts)
    assert result.merged_any is False


def test_iteration_with_shell_engine(tmp_path: Path):
    target = _target(tmp_path)
    optimizer = tmp_path / "optimizer.py"
    optimizer.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "args = p.parse_args()\n"
        "src = pathlib.Path(args.before).read_text()\n"
        "src = src.replace('return value * 2', 'return value + value')\n"
        "pathlib.Path(args.after).write_text(src)\n"
    )
    engine = ShellEngine(
        command_template=(
            f"{sys.executable} {optimizer} --before {{before}} --after {{after}}"
        )
    )
    config = _config(
        tmp_path, engine, max_attempts=3, merge_mode="auto", target=target
    )
    result = run_iteration(config)
    assert result.merged_any
    assert result.stopped_reason == "merge"


def test_cli_iterate_runs_against_target(tmp_path: Path, capsys):
    target = _target(tmp_path)
    optimizer = tmp_path / "optimizer.py"
    optimizer.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "args = p.parse_args()\n"
        "src = pathlib.Path(args.before).read_text()\n"
        "src = src.replace('return value * 2', 'return value + value')\n"
        "pathlib.Path(args.after).write_text(src)\n"
    )
    exit_code = cli_main([
        str(target),
        "--engine", "shell",
        "--engine-command",
        f"{sys.executable} {optimizer} --before {{before}} --after {{after}}",
        "--proposals-dir", str(tmp_path / "proposals"),
        "--ledger", str(tmp_path / "ledger.jsonl"),
        "--max-attempts", "2",
        "--duration", "30",
        "--merge-mode", "auto",
    ])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "attempts:" in captured.out
    assert "last decision:" in captured.out


def test_cli_iterate_rejects_missing_target(tmp_path: Path, capsys):
    exit_code = cli_main([
        str(tmp_path / "nowhere.py"),
        "--engine", "shell",
        "--engine-command", "echo hi",
    ])
    assert exit_code == 2


def test_cli_iterate_rejects_missing_shell_command(tmp_path: Path, capsys):
    target = _target(tmp_path)
    exit_code = cli_main([
        str(target),
        "--engine", "shell",
    ])
    assert exit_code == 2
