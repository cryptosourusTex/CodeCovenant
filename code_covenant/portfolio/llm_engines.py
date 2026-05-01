"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.llm_engines            ║
# ║ purpose:      Thin adapters for external LLM command-line    ║
# ║               tools (OpenAI Codex CLI, Anthropic Claude      ║
# ║               Code CLI). Both delegate to ShellEngine with   ║
# ║               an output_mode='stdout' default — LLM CLIs     ║
# ║               typically emit the candidate source on stdout. ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - EngineContext + user-supplied command_template           ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - EngineResult (delegated to ShellEngine)                  ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must require the caller to provide a command_template    ║
# ║   - Must preserve the engine's distinctive name for ledger   ║
# ║     analytics                                                ║
# ║   - Must never shell out without the user's explicit         ║
# ║     template                                                 ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - name is always 'codex' or 'claude-code'                  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Spawns a subprocess (via ShellEngine)                    ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not ship fake default command_templates               ║
# ║   - Do not silently change output_mode from stdout           ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] thin, obvious delegation                       ║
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

from dataclasses import dataclass

from code_covenant.portfolio.engines import (
    EngineContext,
    EngineResult,
    ShellEngine,
)


@dataclass
class CodexEngine:
    """Adapter for the OpenAI Codex CLI (or any Codex-compatible override).

    Defaults assume the Codex CLI emits the candidate source on stdout. The
    command_template is required because the exact invocation depends on the
    user's Codex binary and version — we do not ship a fixed contract here.
    """

    command_template: str
    name: str = "codex"
    env: dict[str, str] | None = None
    output_mode: str = "stdout"

    def propose(self, ctx: EngineContext) -> EngineResult:
        return ShellEngine(
            command_template=self.command_template,
            name=self.name,
            env=self.env,
            output_mode=self.output_mode,
        ).propose(ctx)


@dataclass
class ClaudeCodeEngine:
    """Adapter for the Anthropic Claude Code CLI.

    Defaults match the `claude -p --output-format text` print-mode convention:
    Claude Code prints the candidate source on stdout and the engine captures
    it. The command_template is required because the prompt and flags depend
    on the user's environment.
    """

    command_template: str
    name: str = "claude-code"
    env: dict[str, str] | None = None
    output_mode: str = "stdout"

    def propose(self, ctx: EngineContext) -> EngineResult:
        return ShellEngine(
            command_template=self.command_template,
            name=self.name,
            env=self.env,
            output_mode=self.output_mode,
        ).propose(ctx)
