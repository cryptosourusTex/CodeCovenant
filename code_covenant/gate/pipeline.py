"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.pipeline                    ║
# ║ purpose:      Orchestrate one proposal evaluation: snapshot, ║
# ║               gate, grade, decide, persist, merge if safe.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - config: ProposalConfig                                   ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - ProposalResult summarising the run                       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Restore target after test or benchmark gates             ║
# ║   - Never merge on reject or review                          ║
# ║   - Emit a ledger entry for every run                        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Target byte-identical pre-run unless decision==merge     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads and may write the target file                      ║
# ║   - Writes to proposals_dir and ledger_path                  ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not skip rollback when a gate raises                  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] rollback on every failure path              ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from code_covenant.analytics.metrics import parse_metric_lines
from code_covenant.contracts.parser import parse_first_cpc
from code_covenant.contracts.validator import validate_cpc
from code_covenant.gate.checkpoint import restore_checkpoint, save_checkpoint
from code_covenant.gate.diff import unified_diff
from code_covenant.gate.folder import build_proposal_folder, write_proposal_artifacts
from code_covenant.gate.gates import (
    GateResult,
    benchmark_gate,
    compile_gate,
    test_gate,
)
from code_covenant.gate.grading import (
    Decision,
    decide,
    grade_risk,
    select_grades,
)
from code_covenant.gate.history import append_benchmark_row
from code_covenant.gate.ledger import append_ledger_entry
from code_covenant.gate.proposal_config import ProposalConfig, ProposalResult
from code_covenant.gate.reports import (
    build_benchmark_history_row,
    build_ledger_entry,
    build_metrics_payload,
)


def evaluate_proposal(config: ProposalConfig) -> ProposalResult:
    """Evaluate a single proposal and record its outcome."""
    before_source = config.target_path.read_text(encoding="utf-8")
    after_source = config.after_source
    before_cpc = parse_first_cpc(before_source)
    after_cpc = parse_first_cpc(after_source)
    module = _module_name(before_cpc, after_cpc, config.target_path)
    proposal_id = _generate_proposal_id()
    folder = build_proposal_folder(config.proposals_dir, module, proposal_id)

    from code_covenant.prediction_loop import predict_or_skip

    prediction = predict_or_skip(
        config.predictor, before_cpc, before_source, after_source
    )

    compile_result = compile_gate(after_source, filename=str(config.target_path))
    test_result, benchmark_result = _run_runtime_gates(
        config, after_source, folder, compile_result.ok
    )

    after_issues = _validator_issues(after_cpc)
    grades = select_grades(
        before_source=before_source,
        after_source=after_source,
        before_cpc=before_cpc,
        after_cpc=after_cpc,
        semantic_grader=config.semantic_grader,
    )
    risk = grade_risk(before_cpc or after_cpc)
    decision = decide(
        compile_result,
        test_result,
        benchmark_result,
        grades,
        risk,
        config.merge_mode,
        after_issues,
    )
    metric_after = _extract_benchmark_metrics(benchmark_result)
    decision = _apply_improvement_gate(config, decision, module, metric_after)
    diff_text = unified_diff(before_source, after_source)
    metrics = build_metrics_payload(
        proposal_id=proposal_id,
        compile_result=compile_result,
        test_result=test_result,
        benchmark_result=benchmark_result,
        before_source=before_source,
        after_source=after_source,
        risk=risk,
        after_issues=after_issues,
    )
    write_proposal_artifacts(
        folder,
        before_source=before_source,
        after_source=after_source,
        diff_text=diff_text,
        metrics=metrics,
        constraint_grade=[g.as_dict() for g in grades],
        decision=decision.as_dict(),
        rationale=config.rationale,
    )

    merged = _maybe_merge(config, decision, after_source)
    entry = build_ledger_entry(
        target_path=config.target_path,
        module=module,
        proposal_id=proposal_id,
        folder=folder,
        decision=decision,
        compile_result=compile_result,
        test_result=test_result,
        benchmark_result=benchmark_result,
        grades=grades,
        risk=risk,
        merged=merged,
        before_source=before_source,
        before_cpc=before_cpc,
        after_cpc=after_cpc,
        run_id=config.run_id,
        iteration_id=config.iteration_id,
        parent_proposal_id=config.parent_proposal_id,
        engine_name=config.engine_name,
        prompt_template=config.prompt_template,
    )
    if metric_after:
        entry["metric_after"] = dict(metric_after)
    from code_covenant.prediction_loop import resolve_ledger_fields

    prediction_dict, attribution_dict = resolve_ledger_fields(
        prediction=prediction,
        fallback_summary=config.prediction_summary,
        actual_decision=decision.outcome,
        actual_reason=decision.reason,
        metric_after=metric_after,
    )
    if prediction_dict is not None:
        entry["prediction_summary"] = prediction_dict
    if attribution_dict is not None:
        entry["attribution_summary"] = attribution_dict
    append_ledger_entry(config.ledger_path, entry)
    if benchmark_result is not None and config.benchmark_history_path is not None:
        append_benchmark_row(
            config.benchmark_history_path,
            build_benchmark_history_row(
                proposal_id=proposal_id,
                module=module,
                target_path=config.target_path,
                benchmark_result=benchmark_result,
                run_id=config.run_id,
                iteration_id=config.iteration_id,
            ),
        )

    return ProposalResult(
        target_path=config.target_path,
        module=module,
        proposal_id=proposal_id,
        folder=folder,
        decision=decision.outcome,
        reason=decision.reason,
        metrics=metrics,
        constraint_grades=[g.as_dict() for g in grades],
        risk_grade=risk,
        diff=diff_text,
        merged=merged,
        ledger_entry=entry,
    )


def rollback_proposal(
    proposals_dir: Path, module: str, proposal_id: str, target: Path
) -> None:
    """Restore target from the before.py snapshot in the proposal folder."""
    folder = proposals_dir / module / proposal_id
    before_path = folder / "before.py"
    if not before_path.exists():
        raise FileNotFoundError(f"missing before.py for rollback: {before_path}")
    target.write_bytes(before_path.read_bytes())


def _run_runtime_gates(
    config: ProposalConfig,
    after_source: str,
    folder: Path,
    compile_passed: bool,
) -> tuple[GateResult | None, GateResult | None]:
    """Apply after_source to target, run test/benchmark, always restore."""
    test_result: GateResult | None = None
    benchmark_result: GateResult | None = None
    if not compile_passed:
        return test_result, benchmark_result
    if not (config.test_command or config.benchmark_command):
        return test_result, benchmark_result
    checkpoint_path = folder / "checkpoint.py"
    save_checkpoint(config.target_path, checkpoint_path)
    try:
        config.target_path.write_bytes(after_source.encode("utf-8"))
        if config.test_command:
            test_result = test_gate(
                config.test_command, config.cwd, config.timeout_s
            )
        if config.benchmark_command:
            benchmark_result = benchmark_gate(
                config.benchmark_command, config.cwd, config.timeout_s
            )
    finally:
        restore_checkpoint(config.target_path, checkpoint_path)
        # The intra-run checkpoint is redundant after restore — `before.py`
        # is the canonical rollback artifact recorded in the ledger.
        try:
            checkpoint_path.unlink()
        except OSError:
            pass
    return test_result, benchmark_result


def _maybe_merge(
    config: ProposalConfig, decision: Decision, after_source: str
) -> bool:
    if decision.outcome != "merge":
        return False
    config.target_path.write_bytes(after_source.encode("utf-8"))
    return True


def _module_name(
    before_cpc: dict[str, Any] | None,
    after_cpc: dict[str, Any] | None,
    target_path: Path,
) -> str:
    for cpc in (before_cpc, after_cpc):
        if cpc and isinstance(cpc.get("module"), str) and cpc["module"].strip():
            return cpc["module"].strip()
    return target_path.stem


def _generate_proposal_id() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{secrets.token_hex(2)}"


def _validator_issues(after_cpc: dict[str, Any] | None) -> list[str]:
    if after_cpc is None:
        return []
    return [str(issue) for issue in validate_cpc(after_cpc)]


def _extract_benchmark_metrics(benchmark_result: GateResult | None) -> dict[str, float]:
    if benchmark_result is None:
        return {}
    return parse_metric_lines(benchmark_result.stdout or "")


def _apply_improvement_gate(
    config: ProposalConfig,
    decision: Decision,
    module: str,
    metric_after: dict[str, float],
) -> Decision:
    """Demote merge -> review when metric_after fails to beat the prior baseline."""
    if not config.require_metric_improvement:
        return decision
    if decision.outcome != "merge":
        return decision
    from code_covenant.gate.improvement import (
        evaluate_improvement,
        find_baseline_metrics,
    )

    baseline = find_baseline_metrics(config.ledger_path, module)
    verdict = evaluate_improvement(
        candidate_metrics=metric_after,
        baseline_metrics=baseline,
        minimize=config.minimize_metrics,
    )
    if verdict.improved:
        return decision
    return Decision(
        outcome="review",
        reason=f"improvement gate demoted merge: {verdict.reason}",
    )


