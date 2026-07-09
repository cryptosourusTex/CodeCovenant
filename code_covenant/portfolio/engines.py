"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.engines                ║
# ║ purpose:      Engine adapter contract for the portfolio      ║
# ║               runner. Defines EngineContext, EngineResult,   ║
# ║               the Engine protocol, a ShellEngine that runs a ║
# ║               user-supplied command template, and stub       ║
# ║               placeholders for Codex and Claude Code.        ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - EngineContext describing the proposal request            ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - EngineResult with after_source or an error message       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never raise; failures go into EngineResult.error    ║
# ║   - Must respect the configured timeout                      ║
# ║   - Must always write after.py before reading it (shell)     ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - result.ok is True iff after_source is a non-empty str    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - ShellEngine spawns a subprocess                          ║
# ║   - ShellEngine writes to the engine workdir                 ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not allow engines that bypass the gate                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] clean error reporting                       ║
# ║   - [clarity] uniform EngineResult shape                     ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import hashlib
import json
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol


@dataclass
class EngineContext:
    """All inputs an engine needs to produce a proposal."""

    target_path: Path
    before_source: str
    cpc: dict[str, Any]
    program: str
    workdir: Path
    timeout_s: float = 120.0


@dataclass
class EngineResult:
    """Outcome of a single engine proposal attempt."""

    ok: bool
    after_source: str | None
    duration_s: float
    error: str = ""
    prompt_id: str = ""
    raw_output: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class Engine(Protocol):
    """Any callable that turns an EngineContext into an EngineResult."""

    name: str

    def propose(self, ctx: EngineContext) -> EngineResult: ...


@dataclass
class ShellEngine:
    """Engine that delegates proposals to a user-supplied shell command.

    output_mode='file'   — the subprocess writes the after-source to {after};
                           the engine reads that path.
    output_mode='stdout' — the subprocess prints the after-source to stdout;
                           the engine uses captured stdout as the after-source.
    """

    command_template: str
    name: str = "shell"
    env: dict[str, str] | None = None
    output_mode: str = "file"

    def propose(self, ctx: EngineContext) -> EngineResult:
        start = time.perf_counter()
        ctx.workdir.mkdir(parents=True, exist_ok=True)
        before_path = ctx.workdir / "before.py"
        cpc_path = ctx.workdir / "cpc.json"
        program_path = ctx.workdir / "program.md"
        after_path = ctx.workdir / "after.py"
        before_path.write_text(ctx.before_source, encoding="utf-8")
        cpc_path.write_text(json.dumps(ctx.cpc, indent=2), encoding="utf-8")
        program_path.write_text(ctx.program, encoding="utf-8")
        try:
            rendered = self.command_template.format(
                target=str(ctx.target_path),
                before=str(before_path),
                after=str(after_path),
                cpc=str(cpc_path),
                program=str(program_path),
                workdir=str(ctx.workdir),
            )
        except KeyError as exc:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error=f"unknown placeholder in command template: {exc}",
                prompt_id=_prompt_id(self.command_template),
            )
        return self._invoke_and_read(
            rendered, after_path, ctx, start
        )

    def _invoke_and_read(
        self,
        rendered: str,
        after_path: Path,
        ctx: EngineContext,
        start: float,
    ) -> EngineResult:
        prompt_id = _prompt_id(self.command_template)
        try:
            argv = shlex.split(rendered)
        except ValueError as exc:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error=f"could not parse command: {exc}",
                prompt_id=prompt_id,
            )
        try:
            completed = subprocess.run(  # noqa: S603
                argv,
                cwd=str(ctx.workdir),
                capture_output=True,
                text=True,
                timeout=ctx.timeout_s,
                env=self.env,
                check=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error=f"engine command failed: {exc}",
                prompt_id=prompt_id,
            )
        if completed.returncode != 0:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error=f"engine exit {completed.returncode}: {completed.stderr[-200:]}",
                prompt_id=prompt_id,
                raw_output=completed.stdout,
            )
        return self._read_output(
            after_path, completed.stdout, prompt_id, start
        )

    def _read_output(
        self,
        after_path: Path,
        stdout: str,
        prompt_id: str,
        start: float,
    ) -> EngineResult:
        if self.output_mode == "stdout":
            if not stdout:
                return EngineResult(
                    ok=False,
                    after_source=None,
                    duration_s=time.perf_counter() - start,
                    error="engine produced no stdout",
                    prompt_id=prompt_id,
                )
            return EngineResult(
                ok=True,
                after_source=stdout,
                duration_s=time.perf_counter() - start,
                prompt_id=prompt_id,
                raw_output=stdout,
            )
        if not after_path.exists():
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error=f"engine did not write {after_path}",
                prompt_id=prompt_id,
                raw_output=stdout,
            )
        after_source = after_path.read_text(encoding="utf-8")
        return EngineResult(
            ok=True,
            after_source=after_source,
            duration_s=time.perf_counter() - start,
            prompt_id=prompt_id,
            raw_output=stdout,
        )


@dataclass
class ScriptedEngine:
    """Engine backed by a Python callable. Useful for tests and embedded use."""

    fn: Callable[[EngineContext], str]
    name: str = "scripted"
    prompt_label: str = ""

    def propose(self, ctx: EngineContext) -> EngineResult:
        start = time.perf_counter()
        prompt_id = self.prompt_label or _prompt_id(self.name + repr(self.fn))
        try:
            after = self.fn(ctx)
        except Exception as exc:  # noqa: BLE001 (intentional catch-all)
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error=f"scripted engine raised: {exc!r}",
                prompt_id=prompt_id,
            )
        if not isinstance(after, str) or not after:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error="scripted engine returned empty or non-string output",
                prompt_id=prompt_id,
            )
        return EngineResult(
            ok=True,
            after_source=after,
            duration_s=time.perf_counter() - start,
            prompt_id=prompt_id,
        )


def make_engine(
    kind: str,
    *,
    command_template: str = "",
    output_mode: str = "",
) -> Engine:
    """Factory for the built-in engines."""
    from code_covenant.portfolio.llm_engines import (
        ClaudeCodeEngine,
        CodexEngine,
    )

    if kind == "shell":
        if not command_template:
            raise ValueError("shell engine requires a command_template")
        mode = output_mode or "file"
        return ShellEngine(command_template=command_template, output_mode=mode)
    if kind == "codex":
        if not command_template:
            raise ValueError("codex engine requires a command_template")
        mode = output_mode or "stdout"
        return CodexEngine(command_template=command_template, output_mode=mode)
    if kind in ("claude-code", "claude_code"):
        if not command_template:
            raise ValueError("claude-code engine requires a command_template")
        mode = output_mode or "stdout"
        return ClaudeCodeEngine(
            command_template=command_template, output_mode=mode
        )
    if kind == "model":
        # The model-driven engine. From the factory/CLI it is backed by a real
        # LLM CLI (via ClaudeCodeEngine) — no fake default template. For the
        # offline/deterministic verifier, construct ModelEngine directly with an
        # in-process proposer (see portfolio.model_engine).
        if not command_template:
            raise ValueError(
                "model engine requires a command_template (the LLM CLI that "
                "drives proposals); for an offline/deterministic proposer, "
                "construct ModelEngine(proposer=...) directly"
            )
        from code_covenant.portfolio.model_engine import (
            ModelEngine,
            llm_cli_proposer,
        )

        mode = output_mode or "stdout"
        return ModelEngine(
            proposer=llm_cli_proposer(command_template, output_mode=mode),
            prompt_label="model-cli",
        )
    raise ValueError(f"unknown engine kind: {kind!r}")


def _prompt_id(template: str) -> str:
    digest = hashlib.sha256(template.encode("utf-8")).hexdigest()
    return digest[:12]
