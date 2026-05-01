"""Unit tests for code_covenant.gate.gates (compile/test/benchmark)."""

from __future__ import annotations

import sys
from pathlib import Path

from code_covenant.gate.gates import benchmark_gate, compile_gate, test_gate


def test_compile_gate_passes_on_valid_python():
    result = compile_gate("def foo():\n    return 1\n")
    assert result.ok
    assert result.name == "compile"
    assert result.error == ""


def test_compile_gate_fails_on_syntax_error():
    result = compile_gate("def broken(:\n    pass\n")
    assert not result.ok
    assert "SyntaxError" in result.error


def test_compile_gate_records_duration():
    result = compile_gate("x = 1\n")
    assert result.duration_s >= 0


def test_test_gate_runs_shell_command_and_captures_stdout(tmp_path: Path):
    result = test_gate(f"{sys.executable} -c \"print('hello')\"", cwd=tmp_path)
    assert result.ok, result.stderr
    assert result.exit_code == 0
    assert "hello" in result.stdout


def test_test_gate_reports_nonzero_exit_code():
    result = test_gate(f"{sys.executable} -c \"import sys; sys.exit(3)\"")
    assert not result.ok
    assert result.exit_code == 3


def test_test_gate_times_out(tmp_path: Path):
    result = test_gate(
        f"{sys.executable} -c \"import time; time.sleep(5)\"",
        cwd=tmp_path,
        timeout_s=0.3,
    )
    assert not result.ok
    assert "timeout" in result.error


def test_test_gate_handles_missing_command():
    result = test_gate("__definitely_not_a_command__")
    assert not result.ok
    assert "not found" in result.error.lower() or result.error


def test_test_gate_handles_unparseable_command():
    result = test_gate('echo "unterminated quote')
    assert not result.ok
    assert result.error


def test_benchmark_gate_is_alias_of_subprocess_run():
    result = benchmark_gate(f"{sys.executable} -c \"print('bench')\"")
    assert result.ok
    assert result.name == "benchmark"
    assert "bench" in result.stdout
