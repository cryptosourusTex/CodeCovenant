"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.llm                              ║
# ║ purpose:      Generic LLM-query adapter used by the semantic ║
# ║               constraint grader and the CPC refiner. Defines ║
# ║               the LLMAdapter protocol plus two concrete      ║
# ║               implementations: ShellLLMAdapter (subprocess   ║
# ║               with stdin prompt) and ScriptedLLMAdapter      ║
# ║               (Python callable, used in tests).              ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - command_template / Python callable                       ║
# ║   - prompt: str                                              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - str response                                             ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must raise LLMError on subprocess failure                ║
# ║   - Must respect timeout_s                                   ║
# ║   - Must never log or persist the prompt                     ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - query() returns a str on success                         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - ShellLLMAdapter spawns a subprocess                      ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not silently swallow non-zero exit codes              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] clean error reporting                       ║
# ║   - [clarity] one obvious adapter shape                      ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       llm                                            ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import shlex
import subprocess
from dataclasses import dataclass
from typing import Callable, Protocol


class LLMError(RuntimeError):
    """Raised when an LLM query fails (timeout, non-zero exit, parse failure)."""


class LLMAdapter(Protocol):
    """Anything that can turn a prompt string into a response string."""

    name: str

    def query(self, prompt: str) -> str: ...


@dataclass
class ShellLLMAdapter:
    """LLM adapter backed by a subprocess. The prompt is passed via stdin."""

    command_template: str
    name: str = "shell-llm"
    timeout_s: float = 60.0
    env: dict[str, str] | None = None

    def query(self, prompt: str) -> str:
        if not self.command_template.strip():
            raise LLMError("ShellLLMAdapter requires a non-empty command_template")
        try:
            argv = shlex.split(self.command_template)
        except ValueError as exc:
            raise LLMError(f"could not parse command: {exc}") from exc
        try:
            completed = subprocess.run(  # noqa: S603 (caller-provided command)
                argv,
                input=prompt,
                capture_output=True,
                text=True,
                timeout=self.timeout_s,
                env=self.env,
                check=False,
            )
        except FileNotFoundError as exc:
            raise LLMError(f"command not found: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise LLMError(f"timeout after {self.timeout_s}s") from exc
        if completed.returncode != 0:
            tail = (completed.stderr or "").strip()[-200:]
            raise LLMError(
                f"LLM exit {completed.returncode}: {tail}"
            )
        return completed.stdout


@dataclass
class ScriptedLLMAdapter:
    """LLM adapter backed by a Python callable; intended for tests and embedded use."""

    fn: Callable[[str], str]
    name: str = "scripted-llm"

    def query(self, prompt: str) -> str:
        try:
            response = self.fn(prompt)
        except Exception as exc:  # noqa: BLE001 (intentional catch-all)
            raise LLMError(f"scripted LLM raised: {exc!r}") from exc
        if not isinstance(response, str):
            raise LLMError(
                f"scripted LLM returned {type(response).__name__}, expected str"
            )
        return response
