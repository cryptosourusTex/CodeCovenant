"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.model_engine           ║
# ║ purpose:      A model-driven Engine for the portfolio runner.║
# ║               Delegates candidate generation to a `proposer` ║
# ║               (ctx -> after_source). Two backings: an        ║
# ║               in-process deterministic proposer (offline,    ║
# ║               for the verifier) and a real LLM CLI reached   ║
# ║               through the existing ClaudeCodeEngine.         ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - EngineContext describing the proposal request            ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - EngineResult with after_source or an error message       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never raise; failures go into EngineResult.error    ║
# ║   - Built-in scratch writes stay under ctx.workdir           ║
# ║   - Embedded proposers are trusted control-plane code        ║
# ║   - Must respect the configured timeout                      ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - result.ok is True iff after_source is a non-empty str    ║
# ║   - The engine proposes; it never selects or merges          ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes scratch (before/cpc/program/after) under workdir  ║
# ║   - The LLM-CLI proposer spawns a subprocess (via ShellEngine)║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not let the engine touch the gate or champion table   ║
# ║   - Do not describe embedded callables as process-confined   ║
# ║   - Do not ship a fake default command_template              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] every failure becomes EngineResult.error    ║
# ║   - [clarity] a pluggable proposer seam                      ║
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

import json
import time
from dataclasses import dataclass
from typing import Callable

from code_covenant.portfolio.engines import (
    EngineContext,
    EngineResult,
    _prompt_id,
)

# A proposer turns a proposal request into candidate source. It MAY raise — the
# ModelEngine converts any exception into EngineResult(ok=False, error=...), so the
# safety invariant "the engine never raises" is preserved no matter what the
# proposer does.
Proposer = Callable[[EngineContext], str]


@dataclass
class ModelEngine:
    """A model-driven Engine: it *thinks* (via `proposer`) about a mutation of
    `ctx.before_source` and returns it as a candidate. It sits strictly BELOW the
    lab's path guards (run_lab → run_portfolio → engine.propose). Subprocess
    proposers must also honor EngineContext.require_confinement; path containment
    alone is not process isolation. It proposes; the portfolio gate decides
    merge/reject/review and the champion table records the winner.
    """

    proposer: Proposer
    name: str = "model"
    prompt_label: str = "model"

    def propose(self, ctx: EngineContext) -> EngineResult:
        start = time.perf_counter()
        # Stable per-strategy prompt_id so lineage/ledger analytics can attribute
        # proposals (the lineage walk keys on this downstream).
        pid = _prompt_id(self.prompt_label or self.name)
        try:
            ctx.workdir.mkdir(parents=True, exist_ok=True)
            # Blast-radius parity with ShellEngine: the SAME scratch surface, all
            # under ctx.workdir — before.py, cpc.json, program.md (and after.py
            # below). No path outside the workdir is ever touched.
            (ctx.workdir / "before.py").write_text(ctx.before_source, encoding="utf-8")
            (ctx.workdir / "cpc.json").write_text(json.dumps(ctx.cpc, indent=2), encoding="utf-8")
            (ctx.workdir / "program.md").write_text(ctx.program, encoding="utf-8")
            after = self.proposer(ctx)
        except Exception as exc:  # noqa: BLE001 — never raise past here (S3 depends on it)
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error=f"model engine failed: {exc!r}",
                prompt_id=pid,
            )
        if not isinstance(after, str) or not after:
            return EngineResult(
                ok=False,
                after_source=None,
                duration_s=time.perf_counter() - start,
                error="model engine returned empty or non-string output",
                prompt_id=pid,
            )
        try:
            (ctx.workdir / "after.py").write_text(after, encoding="utf-8")
        except OSError:
            pass  # scratch write is best-effort; the return value is authoritative
        return EngineResult(
            ok=True,
            after_source=after,
            duration_s=time.perf_counter() - start,
            prompt_id=pid,
        )


# --- in-process deterministic proposers (offline; for the verifier + embedding) --


def strip_lines_proposer(marker: str) -> Proposer:
    """A conservative, deterministic proposer: drop every source line containing
    ``marker`` (e.g. a redundant-comment tag). Behavior-preserving when the marked
    lines are inert — the perfect *plantable* improvement for the verifier."""

    def _propose(ctx: EngineContext) -> str:
        kept = [ln for ln in ctx.before_source.splitlines(keepends=True) if marker not in ln]
        return "".join(kept)

    return _propose


def append_comment_proposer(comment: str) -> Proposer:
    """A deterministic *non-improving* proposer: append a harmless comment. Valid
    and CPC-preserving, but moves no metric — used to prove the improvement gate
    demotes a null variant (it must NOT become champion)."""

    def _propose(ctx: EngineContext) -> str:
        src = ctx.before_source
        if not src.endswith("\n"):
            src += "\n"
        return src + f"# {comment}\n"

    return _propose


@dataclass
class SequenceProposer:
    """Cycle through several proposers, one per call — so a single round yields
    multiple *model-generated variants* and champion selection runs over them."""

    proposers: list  # list[Proposer]
    index: int = 0

    def __call__(self, ctx: EngineContext) -> str:
        if not self.proposers:
            raise ValueError("SequenceProposer needs at least one proposer")
        proposer = self.proposers[self.index % len(self.proposers)]
        self.index += 1
        return proposer(ctx)


# --- production proposer: a real LLM CLI via the existing adapters ---------------


def llm_cli_proposer(
    command_template: str,
    *,
    output_mode: str = "stdout",
    subdir: str = "llm",
) -> Proposer:
    """Back the model engine with a real LLM CLI through the existing
    ``ClaudeCodeEngine`` delegation (the preferred production path). The inner
    engine writes ONLY under ``ctx.workdir/<subdir>`` (containment preserved) and
    its subprocess enforces ``ctx.timeout_s``. Any failure raises, which the
    ModelEngine converts into ``EngineResult.error``. No fake default template —
    the caller must supply the CLI command."""
    if not command_template:
        raise ValueError("llm_cli_proposer requires a command_template")

    def _propose(ctx: EngineContext) -> str:
        from code_covenant.portfolio.llm_engines import ClaudeCodeEngine

        inner = ClaudeCodeEngine(command_template=command_template, output_mode=output_mode)
        sub_ctx = EngineContext(
            target_path=ctx.target_path,
            before_source=ctx.before_source,
            cpc=ctx.cpc,
            program=ctx.program,
            workdir=ctx.workdir / subdir,  # stays under ctx.workdir
            timeout_s=ctx.timeout_s,
            attempt_index=ctx.attempt_index,
            feedback=ctx.feedback,
            require_confinement=ctx.require_confinement,
            allow_network=ctx.allow_network,
        )
        result = inner.propose(sub_ctx)
        if not result.ok or not result.after_source:
            raise RuntimeError(result.error or "llm cli produced no output")
        return result.after_source

    return _propose
