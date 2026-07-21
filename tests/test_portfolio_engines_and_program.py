"""Unit tests for portfolio.engines and portfolio.program."""

from __future__ import annotations

import shlex
import sys
from pathlib import Path

import pytest

from code_covenant.piranha.utility_engine import UtilityMutationEngine
from code_covenant.portfolio.engines import (
    EngineContext,
    ShellEngine,
    make_engine,
)
from code_covenant.portfolio.llm_engines import ClaudeCodeEngine, CodexEngine
from code_covenant.portfolio.program import program_for_cpc

_PY = shlex.quote(sys.executable)


def _ctx(tmp_path: Path, target: Path, before: str, cpc: dict) -> EngineContext:
    return EngineContext(
        target_path=target,
        before_source=before,
        cpc=cpc,
        program="program text",
        workdir=tmp_path / "engine_work",
        timeout_s=5.0,
    )


def _write_optimizer(tmp_path: Path, replacement: str = "return value + value") -> Path:
    script = tmp_path / "optimizer.py"
    script.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "args = p.parse_args()\n"
        f"src = pathlib.Path(args.before).read_text().replace('return value * 2', {replacement!r})\n"
        "pathlib.Path(args.after).write_text(src)\n"
    )
    return script


def test_shell_engine_reads_after_file_after_subprocess(tmp_path: Path):
    script = _write_optimizer(tmp_path)
    target = tmp_path / "target.py"
    target.write_text("def double(value: int) -> int:\n    return value * 2\n")
    engine = ShellEngine(command_template=(f"{_PY} {script} --before {{before}} --after {{after}}"))
    result = engine.propose(_ctx(tmp_path, target, target.read_text(), {"module": "demo"}))
    assert result.ok, result.error
    assert result.after_source is not None
    assert "return value + value" in result.after_source
    assert result.prompt_id


def test_shell_engine_reports_missing_after_file(tmp_path: Path):
    # Exit 0 but never write the after file.
    engine = ShellEngine(command_template=f'{_PY} -c "pass"')
    target = tmp_path / "target.py"
    target.write_text("def foo(): pass\n")
    result = engine.propose(_ctx(tmp_path, target, target.read_text(), {}))
    assert not result.ok
    assert "did not write" in result.error


def test_shell_engine_surfaces_nonzero_exit(tmp_path: Path):
    engine = ShellEngine(command_template=f'{_PY} -c "import sys; sys.exit(2)"')
    target = tmp_path / "target.py"
    target.write_text("def foo(): pass\n")
    result = engine.propose(_ctx(tmp_path, target, target.read_text(), {}))
    assert not result.ok
    assert "exit 2" in result.error or "exit" in result.error


def test_shell_engine_rejects_unknown_placeholder(tmp_path: Path):
    engine = ShellEngine(command_template="python {doesnotexist}")
    target = tmp_path / "target.py"
    target.write_text("x = 1\n")
    result = engine.propose(_ctx(tmp_path, target, "x = 1\n", {}))
    assert not result.ok
    assert "unknown placeholder" in result.error


def test_codex_engine_delegates_to_shell(tmp_path: Path):
    engine = CodexEngine(command_template=f'{_PY} -c "print(\\"codex-output\\")"')
    target = tmp_path / "target.py"
    target.write_text("def f(): pass\n")
    result = engine.propose(_ctx(tmp_path, target, target.read_text(), {}))
    assert result.ok, result.error
    assert "codex-output" in (result.after_source or "")


def test_claude_code_engine_delegates_to_shell(tmp_path: Path):
    engine = ClaudeCodeEngine(command_template=f'{_PY} -c "print(\\"claude-output\\")"')
    target = tmp_path / "target.py"
    target.write_text("def f(): pass\n")
    result = engine.propose(_ctx(tmp_path, target, target.read_text(), {}))
    assert result.ok, result.error
    assert "claude-output" in (result.after_source or "")


def test_shell_engine_stdout_mode_returns_captured_output(tmp_path: Path):
    engine = ShellEngine(
        command_template=f'{_PY} -c "print(\\"from-stdout\\")"',
        output_mode="stdout",
    )
    target = tmp_path / "target.py"
    target.write_text("def f(): pass\n")
    result = engine.propose(_ctx(tmp_path, target, target.read_text(), {}))
    assert result.ok, result.error
    assert "from-stdout" in (result.after_source or "")


def test_shell_engine_stdout_mode_fails_on_empty_output(tmp_path: Path):
    engine = ShellEngine(
        command_template=f'{_PY} -c "pass"',
        output_mode="stdout",
    )
    target = tmp_path / "target.py"
    target.write_text("def f(): pass\n")
    result = engine.propose(_ctx(tmp_path, target, target.read_text(), {}))
    assert not result.ok
    assert "no stdout" in result.error


def test_make_engine_returns_expected_types():
    assert isinstance(make_engine("shell", command_template="echo hi"), ShellEngine)
    assert isinstance(make_engine("codex", command_template="codex exec"), CodexEngine)
    assert isinstance(make_engine("claude-code", command_template="claude -p"), ClaudeCodeEngine)
    assert isinstance(make_engine("utility"), UtilityMutationEngine)


def test_make_engine_codex_requires_command_template():
    with pytest.raises(ValueError):
        make_engine("codex")


def test_make_engine_claude_code_requires_command_template():
    with pytest.raises(ValueError):
        make_engine("claude-code")


def test_make_engine_rejects_unknown_kind():
    with pytest.raises(ValueError):
        make_engine("gemini")


def test_make_engine_requires_shell_template():
    with pytest.raises(ValueError):
        make_engine("shell")


def test_program_contains_critical_sections():
    cpc = {
        "module": "demo.mod",
        "purpose": "Compute twice the input.",
        "optimization_targets": ["[speed] lower latency"],
        "constraints": ["Must not raise."],
        "invariants": ["Output deterministic."],
        "forbidden_changes": ["Do not rename."],
        "inputs": ["value: int"],
        "outputs": ["result: int"],
        "side_effects": ["None"],
        "risk_level": "low",
    }
    program = program_for_cpc(cpc)
    assert "Program for demo.mod" in program
    assert "## Constraints you MUST preserve" in program
    assert "[speed] lower latency" in program
    assert "Do not rename." in program


def test_program_handles_missing_optional_fields():
    program = program_for_cpc({"module": "demo.mod", "purpose": "Demo."})
    assert "(none)" in program
    assert "demo.mod" in program
