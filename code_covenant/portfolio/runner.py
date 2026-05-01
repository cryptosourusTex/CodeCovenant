"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.runner                 ║
# ║ purpose:      Timeboxed orchestrator. Loads targets, applies ║
# ║               scope, and loops: engine proposes -> gate      ║
# ║               evaluates -> outcome is classified and         ║
# ║               recorded -> scheduler advances. Emits brief    ║
# ║               artifacts on completion.                       ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - config: PortfolioConfig                                  ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - PortfolioResult summarising the run                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must stop when duration_s has elapsed                    ║
# ║   - Must continue through per-target failures                ║
# ║   - Must record every attempt in the ledger                  ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every attempt has a matching ledger entry                ║
# ║   - Scheduler never returns None while targets exist         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads and may write target files via the gate            ║
# ║   - Writes to output_dir and ledger_path                     ║
# ║   - Spawns engine subprocesses                               ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not bypass the proposal gate                          ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] partial failures do not abort the run       ║
# ║   - [clarity] compact attempt records for the brief          ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.portfolio.brief import write_brief_artifacts
from code_covenant.portfolio.engines import Engine, EngineContext, EngineResult
from code_covenant.portfolio.inventory import TargetRecord, load_targets
from code_covenant.portfolio.program import program_for_cpc
from code_covenant.portfolio.scheduler import TargetScheduler
from code_covenant.portfolio.scope import ScopeFilter, apply_scope
from code_covenant.portfolio.taxonomy import classify_outcome


@dataclass
class PortfolioConfig:
    """Every input a portfolio run needs."""

    source_root: Path
    output_dir: Path
    proposals_dir: Path
    ledger_path: Path
    engine: Engine
    duration_s: float = 600.0
    max_attempts: int | None = None
    merge_mode: str = "review"
    scope: ScopeFilter | None = None
    test_command: str | None = None
    benchmark_command: str | None = None
    gate_timeout_s: float = 120.0
    engine_timeout_s: float = 120.0
    project_cwd: Path | None = None
    run_id: str | None = None
    benchmark_history_path: Path | None = None
    require_metric_improvement: bool = False
    minimize_metrics: frozenset[str] = field(default_factory=frozenset)


@dataclass
class AttemptRecord:
    """One iteration of the portfolio loop."""

    attempt_index: int
    timestamp: str
    target_module: str
    engine: str
    prompt_id: str
    engine_ok: bool
    engine_error: str
    decision: str | None
    reason: str
    risk: str | None
    constraint_grades: list[str]
    failure_dimensions: list[str]
    duration_s: float
    proposal_id: str | None = None
    parent_proposal_id: str | None = None


@dataclass
class PortfolioResult:
    """Aggregate outcome of a portfolio run."""

    targets: list[TargetRecord]
    attempts: list[AttemptRecord] = field(default_factory=list)
    started_at: str = ""
    ended_at: str = ""
    duration_s: float = 0.0
    brief_path: Path | None = None
    heatmap_path: Path | None = None
    analytics_path: Path | None = None


def run_portfolio(config: PortfolioConfig) -> PortfolioResult:
    """Run a timeboxed portfolio pass using the configured engine."""
    config.output_dir.mkdir(parents=True, exist_ok=True)
    config.proposals_dir.mkdir(parents=True, exist_ok=True)
    if config.run_id is None:
        config.run_id = _new_run_id("portfolio")
    if config.benchmark_history_path is None:
        config.benchmark_history_path = config.output_dir / "benchmark_history.tsv"
    targets = apply_scope(load_targets(config.source_root), config.scope)
    result = PortfolioResult(
        targets=targets,
        started_at=_iso_now(),
    )
    if not targets:
        result.ended_at = _iso_now()
        _finalize_artifacts(config, result)
        return result
    scheduler = TargetScheduler(targets=targets)
    started_monotonic = time.monotonic()
    while _should_continue(started_monotonic, result.attempts, config):
        target = scheduler.pick_next()
        attempt = _run_single_attempt(config, target, len(result.attempts) + 1)
        result.attempts.append(attempt)
        scheduler.mark_attempt(
            target=target,
            decision=attempt.decision,
            now=time.monotonic(),
            reason=attempt.reason,
            failure_dimensions=attempt.failure_dimensions,
        )
        if getattr(attempt, "proposal_id", None):
            target.last_proposal_id = attempt.proposal_id
    result.ended_at = _iso_now()
    result.duration_s = time.monotonic() - started_monotonic
    _finalize_artifacts(config, result)
    return result


def _should_continue(
    started_monotonic: float, attempts: list[AttemptRecord], config: PortfolioConfig
) -> bool:
    elapsed = time.monotonic() - started_monotonic
    if elapsed >= config.duration_s:
        return False
    if config.max_attempts is not None and len(attempts) >= config.max_attempts:
        return False
    return True


def _run_single_attempt(
    config: PortfolioConfig, target: TargetRecord, index: int
) -> AttemptRecord:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    workdir = config.output_dir / "engine_workdirs" / f"{timestamp}_{index:04d}"
    before_source = target.file_path.read_text(encoding="utf-8")
    program = program_for_cpc(target.cpc)
    start = time.perf_counter()
    ctx = EngineContext(
        target_path=target.file_path,
        before_source=before_source,
        cpc=target.cpc,
        program=program,
        workdir=workdir,
        timeout_s=config.engine_timeout_s,
    )
    engine_result: EngineResult = config.engine.propose(ctx)
    if not engine_result.ok or not engine_result.after_source:
        return AttemptRecord(
            attempt_index=index,
            timestamp=timestamp,
            target_module=target.module,
            engine=config.engine.name,
            prompt_id=engine_result.prompt_id,
            engine_ok=False,
            engine_error=engine_result.error,
            decision=None,
            reason=engine_result.error,
            risk=None,
            constraint_grades=[],
            failure_dimensions=["engine_error"],
            duration_s=time.perf_counter() - start,
        )
    proposal = evaluate_proposal(
        ProposalConfig(
            target_path=target.file_path,
            after_source=engine_result.after_source,
            proposals_dir=config.proposals_dir,
            ledger_path=config.ledger_path,
            test_command=config.test_command,
            benchmark_command=config.benchmark_command,
            cwd=config.project_cwd,
            merge_mode=config.merge_mode,
            rationale=f"portfolio run attempt #{index} via {config.engine.name}",
            timeout_s=config.gate_timeout_s,
            run_id=config.run_id,
            iteration_id=index,
            parent_proposal_id=_last_proposal_for_target(target),
            engine_name=config.engine.name,
            prompt_template=engine_result.prompt_id,
            benchmark_history_path=config.benchmark_history_path,
            require_metric_improvement=config.require_metric_improvement,
            minimize_metrics=config.minimize_metrics,
        )
    )
    dims = classify_outcome(
        engine_ok=True,
        engine_error="",
        proposal_decision=proposal.decision,
        metrics=proposal.metrics,
        constraint_grades=proposal.constraint_grades,
        risk_grade=proposal.risk_grade,
    )
    return AttemptRecord(
        attempt_index=index,
        timestamp=timestamp,
        target_module=target.module,
        engine=config.engine.name,
        prompt_id=engine_result.prompt_id,
        engine_ok=True,
        engine_error="",
        decision=proposal.decision,
        reason=proposal.reason,
        risk=proposal.risk_grade,
        constraint_grades=[g["grade"] for g in proposal.constraint_grades],
        failure_dimensions=dims,
        duration_s=time.perf_counter() - start,
        proposal_id=proposal.proposal_id,
        parent_proposal_id=target.last_proposal_id,
    )


def _finalize_artifacts(config: PortfolioConfig, result: PortfolioResult) -> None:
    paths = write_brief_artifacts(
        output_dir=config.output_dir,
        targets=result.targets,
        attempts=[_attempt_to_dict(a) for a in result.attempts],
        started_at=result.started_at,
        ended_at=result.ended_at,
        duration_s=result.duration_s,
    )
    result.brief_path = paths.get("brief")
    result.heatmap_path = paths.get("heatmap")
    result.analytics_path = paths.get("analytics")


def _attempt_to_dict(attempt: AttemptRecord) -> dict[str, Any]:
    return {
        "attempt_index": attempt.attempt_index,
        "timestamp": attempt.timestamp,
        "target_module": attempt.target_module,
        "engine": attempt.engine,
        "prompt_id": attempt.prompt_id,
        "engine_ok": attempt.engine_ok,
        "engine_error": attempt.engine_error,
        "decision": attempt.decision,
        "reason": attempt.reason,
        "risk": attempt.risk,
        "constraint_grades": attempt.constraint_grades,
        "failure_dimensions": attempt.failure_dimensions,
        "duration_s": attempt.duration_s,
    }


def _iso_now() -> str:
    return datetime.now(UTC).isoformat()


def _last_proposal_for_target(target: TargetRecord) -> str | None:
    return target.last_proposal_id


def _new_run_id(prefix: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}-{secrets.token_hex(2)}"
