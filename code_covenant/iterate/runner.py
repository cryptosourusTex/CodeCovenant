"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.iterate.runner                   ║
# ║ purpose:      Drive repeated proposal attempts against a     ║
# ║               single target file. Each iteration asks the    ║
# ║               configured engine for an after-source, routes  ║
# ║               it through the gate, and records the outcome.  ║
# ║               Stops at max_attempts, duration, or the first  ║
# ║               merge when stop_on_merge is enabled.           ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - config: IterationConfig                                  ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - IterationResult summarising the run                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never merge without going through the gate          ║
# ║   - Must preserve the ledger across attempts                 ║
# ║   - Must stop once max_attempts or duration is reached       ║
# ║   - Must record every attempt, even engine failures          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - target_path is byte-identical to its pre-run state       ║
# ║     unless one attempt's decision is merge                   ║
# ║   - attempt_index is 1-based and strictly increasing         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads and may write the target file via the gate         ║
# ║   - Writes to proposals_dir, ledger_path, and engine workdirs║
# ║   - May spawn subprocesses through engines and gate commands ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not bypass the gate on any code path                  ║
# ║   - Do not clamp stop_on_merge behind a flag                 ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] partial failures do not abort the loop      ║
# ║   - [clarity] one small orchestration function               ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       iterate                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from code_covenant.contracts.parser import parse_first_cpc
from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.portfolio.engines import Engine, EngineContext, EngineResult
from code_covenant.portfolio.program import program_for_cpc

if TYPE_CHECKING:
    from code_covenant.prediction import Predictor


@dataclass
class IterationConfig:
    """Every input the iterative runner needs."""

    target_path: Path
    engine: Engine
    proposals_dir: Path
    ledger_path: Path
    max_attempts: int = 10
    duration_s: float = 600.0
    merge_mode: str = "review"
    test_command: str | None = None
    benchmark_command: str | None = None
    cwd: Path | None = None
    gate_timeout_s: float = 120.0
    engine_timeout_s: float = 120.0
    stop_on_merge: bool = True
    rationale: str = ""
    workdir_root: Path | None = None
    run_id: str | None = None
    benchmark_history_path: Path | None = None
    predictor: "Predictor | None" = None
    require_metric_improvement: bool = False
    minimize_metrics: frozenset[str] = field(default_factory=frozenset)


@dataclass
class IterationAttempt:
    """Record of one attempt inside an iterative run."""

    index: int
    timestamp: str
    engine_ok: bool
    engine_error: str
    engine_prompt_id: str
    decision: str | None
    reason: str
    risk: str | None
    constraint_grades: list[str] = field(default_factory=list)
    merged: bool = False
    duration_s: float = 0.0
    proposal_folder: Path | None = None
    proposal_id: str | None = None


@dataclass
class IterationResult:
    """Aggregate record returned by run_iteration."""

    target_path: Path
    module: str
    started_at: str
    ended_at: str = ""
    duration_s: float = 0.0
    attempts: list[IterationAttempt] = field(default_factory=list)
    stopped_reason: str = ""
    merged_any: bool = False
    last_decision: str | None = None


def run_iteration(config: IterationConfig) -> IterationResult:
    """Run the iteration loop against config.target_path."""
    config.proposals_dir.mkdir(parents=True, exist_ok=True)
    workdir_root = config.workdir_root or (
        config.proposals_dir.parent / "engine_workdirs"
    )
    workdir_root.mkdir(parents=True, exist_ok=True)
    run_id = config.run_id or _new_run_id("iterate")
    config.run_id = run_id
    before_source = config.target_path.read_text(encoding="utf-8")
    module = _resolve_module(before_source, config.target_path)
    result = IterationResult(
        target_path=config.target_path,
        module=module,
        started_at=_iso_now(),
    )
    started_monotonic = time.monotonic()
    previous_proposal_id: str | None = None
    while True:
        reason = _should_stop(started_monotonic, result.attempts, config)
        if reason is not None:
            result.stopped_reason = reason
            break
        attempt = _run_one_attempt(
            config,
            module,
            len(result.attempts) + 1,
            workdir_root,
            parent_proposal_id=previous_proposal_id,
        )
        result.attempts.append(attempt)
        if attempt.proposal_id is not None:
            previous_proposal_id = attempt.proposal_id
        if attempt.merged:
            result.merged_any = True
            if config.stop_on_merge:
                result.stopped_reason = "merge"
                break
    result.ended_at = _iso_now()
    result.duration_s = time.monotonic() - started_monotonic
    if result.attempts:
        result.last_decision = result.attempts[-1].decision
    return result


def _should_stop(
    started_monotonic: float,
    attempts: list[IterationAttempt],
    config: IterationConfig,
) -> str | None:
    if len(attempts) >= config.max_attempts:
        return "max_attempts"
    if time.monotonic() - started_monotonic >= config.duration_s:
        return "duration"
    return None


def _run_one_attempt(
    config: IterationConfig,
    module: str,
    index: int,
    workdir_root: Path,
    *,
    parent_proposal_id: str | None = None,
) -> IterationAttempt:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    workdir = workdir_root / f"iter_{index:04d}_{timestamp}"
    before_source = config.target_path.read_text(encoding="utf-8")
    cpc = parse_first_cpc(before_source) or {}
    program = program_for_cpc(cpc)
    ctx = EngineContext(
        target_path=config.target_path,
        before_source=before_source,
        cpc=cpc,
        program=program,
        workdir=workdir,
        timeout_s=config.engine_timeout_s,
    )
    start = time.perf_counter()
    engine_result: EngineResult = config.engine.propose(ctx)
    if not engine_result.ok or not engine_result.after_source:
        return IterationAttempt(
            index=index,
            timestamp=timestamp,
            engine_ok=False,
            engine_error=engine_result.error,
            engine_prompt_id=engine_result.prompt_id,
            decision=None,
            reason=engine_result.error,
            risk=None,
            constraint_grades=[],
            merged=False,
            duration_s=time.perf_counter() - start,
        )
    proposal = evaluate_proposal(
        ProposalConfig(
            target_path=config.target_path,
            after_source=engine_result.after_source,
            proposals_dir=config.proposals_dir,
            ledger_path=config.ledger_path,
            test_command=config.test_command,
            benchmark_command=config.benchmark_command,
            cwd=config.cwd,
            merge_mode=config.merge_mode,
            rationale=config.rationale
            or f"iteration attempt #{index} on {module}",
            timeout_s=config.gate_timeout_s,
            run_id=config.run_id,
            iteration_id=index,
            parent_proposal_id=parent_proposal_id,
            engine_name=getattr(config.engine, "name", None),
            prompt_template=engine_result.prompt_id,
            benchmark_history_path=config.benchmark_history_path,
            predictor=config.predictor,
            require_metric_improvement=config.require_metric_improvement,
            minimize_metrics=config.minimize_metrics,
        )
    )
    return IterationAttempt(
        index=index,
        timestamp=timestamp,
        engine_ok=True,
        engine_error="",
        engine_prompt_id=engine_result.prompt_id,
        decision=proposal.decision,
        reason=proposal.reason,
        risk=proposal.risk_grade,
        constraint_grades=[g["grade"] for g in proposal.constraint_grades],
        merged=proposal.merged,
        duration_s=time.perf_counter() - start,
        proposal_folder=proposal.folder,
        proposal_id=proposal.proposal_id,
    )


def _resolve_module(before_source: str, target_path: Path) -> str:
    cpc = parse_first_cpc(before_source)
    if cpc and isinstance(cpc.get("module"), str) and cpc["module"].strip():
        return cpc["module"].strip()
    return target_path.stem


def _iso_now() -> str:
    return datetime.now(UTC).isoformat()


def _new_run_id(prefix: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}-{secrets.token_hex(2)}"
