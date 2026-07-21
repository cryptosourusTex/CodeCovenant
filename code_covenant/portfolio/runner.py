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

import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.gate.ledger import append_ledger_entry, read_ledger
from code_covenant.portfolio.brief import write_brief_artifacts
from code_covenant.portfolio.engines import Engine, EngineContext, EngineResult
from code_covenant.portfolio.inventory import TargetRecord, load_targets
from code_covenant.portfolio.program import program_for_cpc
from code_covenant.portfolio.scheduler import TargetScheduler
from code_covenant.portfolio.scope import ScopeFilter, apply_scope
from code_covenant.portfolio.taxonomy import classify_outcome

if TYPE_CHECKING:
    from code_covenant.piranha.policy import UtilityPolicy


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
    utility_policy: "UtilityPolicy | None" = None
    require_process_confinement: bool = False
    allow_engine_network: bool = False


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
    mutation: dict[str, Any] = field(default_factory=dict)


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
        if getattr(attempt, "proposal_id", None) and attempt.decision == "merge":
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


def _run_single_attempt(config: PortfolioConfig, target: TargetRecord, index: int) -> AttemptRecord:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    workdir = config.output_dir / "engine_workdirs" / f"{timestamp}_{index:04d}"
    before_source = target.file_path.read_text(encoding="utf-8")
    source_hash = hashlib.sha256(before_source.encode("utf-8")).hexdigest()
    program = program_for_cpc(target.cpc)
    start = time.perf_counter()
    parent_proposal_id = _last_merged_proposal(config.ledger_path, target.module)
    require_process_confinement = _process_confinement_required(config)
    ctx = EngineContext(
        target_path=target.file_path,
        before_source=before_source,
        cpc=target.cpc,
        program=program,
        workdir=workdir,
        timeout_s=config.engine_timeout_s,
        attempt_index=index,
        feedback=_feedback_for_target(
            config.ledger_path,
            target.module,
            source_hash=source_hash,
        ),
        require_confinement=require_process_confinement,
        allow_network=config.allow_engine_network,
    )
    try:
        engine_result: EngineResult = config.engine.propose(ctx)
    except Exception as exc:  # noqa: BLE001 - orchestration must preserve the ledger/report
        engine_result = EngineResult(
            ok=False,
            after_source=None,
            duration_s=time.perf_counter() - start,
            error=f"engine escaped its result contract: {exc!r}",
        )
    mutation = _json_safe_metadata(engine_result.extra)
    if not engine_result.ok or not engine_result.after_source:
        proposal_id = _record_engine_failure(
            config=config,
            target=target,
            index=index,
            timestamp=timestamp,
            parent_proposal_id=parent_proposal_id,
            engine_result=engine_result,
            mutation=mutation,
        )
        return AttemptRecord(
            attempt_index=index,
            timestamp=timestamp,
            target_module=target.module,
            engine=config.engine.name,
            prompt_id=engine_result.prompt_id,
            engine_ok=False,
            engine_error=engine_result.error,
            decision="reject",
            reason=engine_result.error,
            risk=None,
            constraint_grades=[],
            failure_dimensions=["engine_error"],
            duration_s=time.perf_counter() - start,
            proposal_id=proposal_id,
            parent_proposal_id=parent_proposal_id,
            mutation=mutation,
        )
    proposal_config = ProposalConfig(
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
        parent_proposal_id=parent_proposal_id,
        engine_name=config.engine.name,
        prompt_template=engine_result.prompt_id,
        benchmark_history_path=config.benchmark_history_path,
        require_metric_improvement=config.require_metric_improvement,
        minimize_metrics=config.minimize_metrics,
        utility_policy=config.utility_policy,
        require_process_confinement=require_process_confinement,
        mutation_metadata=mutation,
    )
    try:
        proposal = evaluate_proposal(proposal_config)
    except Exception as exc:  # noqa: BLE001 - preserve a terminal attempt record
        reason = f"proposal gate escaped its result contract: {exc!r}"
        proposal_id = _record_gate_failure(
            config=config,
            target=target,
            index=index,
            parent_proposal_id=parent_proposal_id,
            reason=reason,
            mutation=mutation,
        )
        return AttemptRecord(
            attempt_index=index,
            timestamp=timestamp,
            target_module=target.module,
            engine=config.engine.name,
            prompt_id=engine_result.prompt_id,
            engine_ok=True,
            engine_error="",
            decision="reject",
            reason=reason,
            risk=None,
            constraint_grades=[],
            failure_dimensions=["gate_error"],
            duration_s=time.perf_counter() - start,
            proposal_id=proposal_id,
            parent_proposal_id=parent_proposal_id,
            mutation=mutation,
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
        parent_proposal_id=parent_proposal_id,
        mutation=mutation,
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
        "proposal_id": attempt.proposal_id,
        "parent_proposal_id": attempt.parent_proposal_id,
        "mutation": dict(attempt.mutation),
    }


def _iso_now() -> str:
    return datetime.now(UTC).isoformat()


def _new_run_id(prefix: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}-{secrets.token_hex(2)}"


def _process_confinement_required(config: PortfolioConfig) -> bool:
    return config.require_process_confinement or bool(
        config.utility_policy and config.utility_policy.require_process_confinement
    )


def _feedback_for_target(
    ledger_path: Path,
    module: str,
    *,
    source_hash: str | None = None,
    limit: int = 20,
) -> tuple[dict[str, Any], ...]:
    try:
        entries = read_ledger(ledger_path)
    except (OSError, json.JSONDecodeError):
        return ()
    feedback: list[dict[str, Any]] = []
    seen_candidate_hashes: set[str] = set()
    for entry in entries:
        if entry.get("module") != module:
            continue
        mutation = entry.get("mutation")
        if not isinstance(mutation, dict):
            mutation = {}
        candidate_hash = mutation.get("candidate_hash")
        candidate_source_hash = mutation.get("source_hash")
        if (
            isinstance(candidate_hash, str)
            and candidate_hash
            and (
                source_hash is None
                or candidate_source_hash is None
                or candidate_source_hash == source_hash
            )
        ):
            seen_candidate_hashes.add(candidate_hash)
        feedback.append(
            {
                "proposal_id": entry.get("proposal_id"),
                "decision": entry.get("decision"),
                "reason": entry.get("reason"),
                "metric_before": entry.get("metric_before"),
                "metric_after": entry.get("metric_after"),
                "mutation": mutation,
            }
        )
    rich_feedback = feedback[-limit:] if limit > 0 else []
    if not seen_candidate_hashes:
        return tuple(rich_feedback)
    seen_summary = {
        "feedback_kind": "seen-candidate-hashes",
        "seen_candidate_hashes": sorted(seen_candidate_hashes),
    }
    return (seen_summary, *rich_feedback)


def _last_merged_proposal(ledger_path: Path, module: str) -> str | None:
    try:
        entries = read_ledger(ledger_path)
    except (OSError, json.JSONDecodeError):
        return None
    for entry in reversed(entries):
        if entry.get("module") == module and entry.get("merged"):
            proposal_id = entry.get("proposal_id")
            return str(proposal_id) if proposal_id else None
    return None


def _json_safe_metadata(value: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    try:
        return json.loads(json.dumps(value, sort_keys=True))
    except (TypeError, ValueError):
        return {}


def _record_engine_failure(
    *,
    config: PortfolioConfig,
    target: TargetRecord,
    index: int,
    timestamp: str,
    parent_proposal_id: str | None,
    engine_result: EngineResult,
    mutation: dict[str, Any],
) -> str:
    proposal_id = f"{timestamp}_engine_{secrets.token_hex(2)}"
    append_ledger_entry(
        config.ledger_path,
        {
            "timestamp": _iso_now(),
            "run_id": config.run_id,
            "iteration_id": index,
            "proposal_id": proposal_id,
            "parent_proposal_id": parent_proposal_id,
            "module": target.module,
            "target": str(target.file_path),
            "file": str(target.file_path),
            "engine": config.engine.name,
            "prompt_template": engine_result.prompt_id,
            "decision": "reject",
            "reason": engine_result.error or "engine produced no candidate",
            "failure_reason": engine_result.error or "engine produced no candidate",
            "result": "rejected",
            "merged": False,
            "metric_before": None,
            "metric_after": None,
            "mutation": mutation,
        },
    )
    return proposal_id


def _record_gate_failure(
    *,
    config: PortfolioConfig,
    target: TargetRecord,
    index: int,
    parent_proposal_id: str | None,
    reason: str,
    mutation: dict[str, Any],
) -> str:
    proposal_id = f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_gate_{secrets.token_hex(2)}"
    append_ledger_entry(
        config.ledger_path,
        {
            "timestamp": _iso_now(),
            "run_id": config.run_id,
            "iteration_id": index,
            "proposal_id": proposal_id,
            "parent_proposal_id": parent_proposal_id,
            "module": target.module,
            "target": str(target.file_path),
            "file": str(target.file_path),
            "engine": config.engine.name,
            "decision": "reject",
            "reason": reason,
            "failure_reason": reason,
            "result": "rejected",
            "merged": False,
            "metric_before": None,
            "metric_after": None,
            "mutation": mutation,
        },
    )
    return proposal_id
