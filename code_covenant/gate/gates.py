"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.gates                       ║
# ║ purpose:      Implementations of the three runtime gates     ║
# ║               used by the proposal pipeline: compile, test,  ║
# ║               and benchmark. Each returns a uniform          ║
# ║               GateResult with duration, exit code, captured  ║
# ║               stdout and stderr.                             ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Source text (compile gate)                               ║
# ║   - Shell command (test and benchmark gates)                 ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - GateResult                                               ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never raise; every failure goes into GateResult     ║
# ║   - Must respect the configured timeout                      ║
# ║   - Must capture both stdout and stderr                      ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - GateResult.ok is True iff exit_code == 0 and no error    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Launches subprocesses for test and benchmark gates       ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not shell out without capturing output                ║
# ║   - Do not remove the timeout                                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] capture every failure mode                  ║
# ║   - [clarity] uniform result shape                           ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import shlex
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from code_covenant.piranha.execution import ConfinementPolicy


@dataclass
class GateResult:
    """Unified result record produced by every gate."""

    name: str
    ok: bool
    duration_s: float
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    error: str = ""
    extra: dict = field(default_factory=dict)


def compile_gate(source: str, filename: str = "<proposal>") -> GateResult:
    """Return GateResult.ok == True if source compiles as Python."""
    start = time.perf_counter()
    try:
        compile(source, filename, "exec")
    except SyntaxError as exc:
        return GateResult(
            name="compile",
            ok=False,
            duration_s=time.perf_counter() - start,
            error=f"SyntaxError: {exc}",
        )
    return GateResult(
        name="compile",
        ok=True,
        duration_s=time.perf_counter() - start,
    )


def test_gate(
    command: str,
    cwd: Path | None = None,
    timeout_s: float = 120.0,
    confinement: "ConfinementPolicy | None" = None,
) -> GateResult:
    """Run a test command under a timeout and return a GateResult."""
    return _run_subprocess_gate("tests", command, cwd, timeout_s, confinement)


test_gate.__test__ = False  # type: ignore[attr-defined]  # not a pytest test case despite the name


def benchmark_gate(
    command: str,
    cwd: Path | None = None,
    timeout_s: float = 120.0,
    confinement: "ConfinementPolicy | None" = None,
) -> GateResult:
    """Run a benchmark command and return a GateResult (no comparison)."""
    return _run_subprocess_gate("benchmark", command, cwd, timeout_s, confinement)


def _decode_io(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    return value


def _run_subprocess_gate(
    name: str,
    command: str,
    cwd: Path | None,
    timeout_s: float,
    confinement: "ConfinementPolicy | None" = None,
) -> GateResult:
    """Shared subprocess runner for test and benchmark gates."""
    start = time.perf_counter()
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        return GateResult(
            name=name,
            ok=False,
            duration_s=time.perf_counter() - start,
            error=f"could not parse command: {exc}",
        )
    try:
        if confinement is not None:
            if cwd is None:
                raise ValueError("confined gates require an explicit cwd")
            from code_covenant.piranha.execution import run_confined

            completed = run_confined(
                argv,
                cwd=cwd,
                timeout_s=timeout_s,
                policy=confinement,
            )
        else:
            completed = subprocess.run(  # noqa: S603 (caller-provided command, by design)
                argv,
                cwd=str(cwd) if cwd else None,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
            )
    except FileNotFoundError as exc:
        return GateResult(
            name=name,
            ok=False,
            duration_s=time.perf_counter() - start,
            error=f"command not found: {exc}",
        )
    except subprocess.TimeoutExpired as exc:
        return GateResult(
            name=name,
            ok=False,
            duration_s=timeout_s,
            error=f"timeout after {timeout_s}s",
            stdout=_decode_io(exc.stdout),
            stderr=_decode_io(exc.stderr),
        )
    except (OSError, RuntimeError, ValueError) as exc:
        return GateResult(
            name=name,
            ok=False,
            duration_s=time.perf_counter() - start,
            error=f"confinement failure: {exc}",
        )
    return GateResult(
        name=name,
        ok=completed.returncode == 0,
        duration_s=time.perf_counter() - start,
        exit_code=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )
