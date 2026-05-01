"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.reports                     ║
# ║ purpose:      Serialisation helpers that flatten GateResult, ║
# ║               ConstraintGrade, and Decision records into the ║
# ║               metrics.json and ledger.jsonl shapes. Emits    ║
# ║               the analytics-layer ledger fields (run_id,     ║
# ║               lineage, engine, prompt, purpose verb, etc.).  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - GateResult, ConstraintGrade, Decision instances          ║
# ║   - Source strings, CPC dicts, run and iteration metadata    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - dict payloads for metrics.json and ledger.jsonl          ║
# ║   - dict payload for benchmark_history.tsv rows              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Output must be JSON-serialisable                         ║
# ║   - Must truncate stdout/stderr tails to bound ledger size   ║
# ║   - Must never mutate input records                          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Ledger entry always carries the full analytics field set ║
# ║     (missing inputs map to null)                             ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not rename existing ledger keys without migration     ║
# ║   - Do not embed full engine output in the ledger            ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] flat, obvious dict shapes                      ║
# ║   - [durability] stable field names over time                ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from code_covenant.gate.diff import diff_summary
from code_covenant.gate.gates import GateResult
from code_covenant.gate.grading import ConstraintGrade, Decision


def gate_result_to_dict(result: GateResult | None) -> dict[str, Any] | None:
    """Flatten a GateResult for on-disk storage, truncating output tails."""
    if result is None:
        return None
    return {
        "name": result.name,
        "ok": result.ok,
        "duration_s": result.duration_s,
        "exit_code": result.exit_code,
        "error": result.error,
        "stdout_tail": result.stdout[-400:] if result.stdout else "",
        "stderr_tail": result.stderr[-400:] if result.stderr else "",
    }


def build_metrics_payload(
    *,
    proposal_id: str,
    compile_result: GateResult,
    test_result: GateResult | None,
    benchmark_result: GateResult | None,
    before_source: str,
    after_source: str,
    risk: str,
    after_issues: list[str],
) -> dict[str, Any]:
    """Build the dict written to metrics.json."""
    return {
        "proposal_id": proposal_id,
        "compile": gate_result_to_dict(compile_result),
        "test": gate_result_to_dict(test_result),
        "benchmark": gate_result_to_dict(benchmark_result),
        "diff_summary": diff_summary(before_source, after_source),
        "risk": risk,
        "after_validator_issues": after_issues,
    }


def build_ledger_entry(
    *,
    target_path: Path,
    module: str,
    proposal_id: str,
    folder: Path,
    decision: Decision,
    compile_result: GateResult,
    test_result: GateResult | None,
    benchmark_result: GateResult | None = None,
    grades: list[ConstraintGrade],
    risk: str,
    merged: bool,
    before_source: str = "",
    before_cpc: dict[str, Any] | None = None,
    after_cpc: dict[str, Any] | None = None,
    run_id: str | None = None,
    iteration_id: int | None = None,
    parent_proposal_id: str | None = None,
    engine_name: str | None = None,
    prompt_template: str | None = None,
) -> dict[str, Any]:
    """Build the analytics-layer dict appended to ledger.jsonl."""
    cpc = before_cpc or {}
    authority_value = cpc.get("authority") if isinstance(cpc.get("authority"), str) else None
    language_value = cpc.get("language") if isinstance(cpc.get("language"), str) else None
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "run_id": run_id,
        "iteration_id": iteration_id,
        "proposal_id": proposal_id,
        "parent_proposal_id": parent_proposal_id,
        "cpc_id": module,
        "module": module,
        "target": str(target_path),
        "file": str(target_path),
        "folder": str(folder),
        "language": language_value,
        "purpose_verb": _purpose_verb(cpc),
        "optimization_target": list(cpc.get("optimization_targets") or []),
        "optimization_dimension": _dimension_tags(cpc),
        "engine": engine_name,
        "prompt_template": prompt_template,
        "risk": risk,
        "risk_level": risk,
        "authority": authority_value,
        "section_size": _line_count(before_source),
        "result": _result_label(decision.outcome, merged),
        "decision": decision.outcome,
        "reason": decision.reason,
        "failure_reason": decision.reason if decision.outcome == "reject" else None,
        "compile_ok": compile_result.ok,
        "compile_passed": compile_result.ok,
        "test_ok": None if test_result is None else test_result.ok,
        "tests_passed": None if test_result is None else test_result.ok,
        "benchmark_ok": None if benchmark_result is None else benchmark_result.ok,
        "constraint_grade": _aggregate_constraint_grade(grades),
        "constraint_grades": [g.grade for g in grades],
        "metric_before": None,
        "metric_after": None,
        "metric_delta": None,
        "noise_floor_verdict": None,
        "pareto_verdict": None,
        "prediction_summary": None,
        "attribution_summary": None,
        "rollback_checkpoint": str(folder / "before.py"),
        "merged": merged,
        "after_cpc_present": after_cpc is not None,
    }


def build_benchmark_history_row(
    *,
    proposal_id: str,
    module: str,
    target_path: Path,
    benchmark_result: GateResult,
    run_id: str | None = None,
    iteration_id: int | None = None,
) -> dict[str, Any]:
    """Build one benchmark_history.tsv row. Caller decides whether to write."""
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "run_id": run_id,
        "iteration_id": iteration_id,
        "proposal_id": proposal_id,
        "module": module,
        "target": str(target_path),
        "benchmark_ok": benchmark_result.ok,
        "exit_code": benchmark_result.exit_code,
        "duration_s": benchmark_result.duration_s,
        "error": benchmark_result.error,
        "stdout_tail": benchmark_result.stdout[-200:] if benchmark_result.stdout else "",
    }


_PURPOSE_STOP_WORDS: frozenset[str] = frozenset(
    {
        "the", "a", "an",
        "this", "that", "these", "those",
        "is", "are", "was", "were", "be", "been", "being",
        "it", "its", "they",
    }
)


def _purpose_verb(cpc: dict[str, Any]) -> str | None:
    purpose = cpc.get("purpose")
    if not isinstance(purpose, str):
        return None
    for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", purpose):
        lowered = token.lower()
        if lowered not in _PURPOSE_STOP_WORDS:
            return lowered
    return None


def _dimension_tags(cpc: dict[str, Any]) -> list[str]:
    raw = cpc.get("optimization_targets") or []
    tags: set[str] = set()
    for item in raw:
        if not isinstance(item, str):
            continue
        match = re.match(r"^\s*\[([a-z_]+)\]", item)
        if match:
            tags.add(match.group(1))
    return sorted(tags)


def _line_count(source: str) -> int | None:
    if not isinstance(source, str) or not source:
        return None
    return len(source.splitlines())


def _result_label(decision: str, merged: bool) -> str:
    if merged:
        return "accepted"
    if decision == "merge":
        return "accepted_pending"
    if decision == "review":
        return "review_queue"
    if decision == "reject":
        return "rejected"
    return decision


def _aggregate_constraint_grade(grades: list[ConstraintGrade]) -> str:
    if not grades:
        return "NONE"
    if any(g.grade == "FAIL" for g in grades):
        return "FAIL"
    if any(g.grade == "PARTIAL" for g in grades):
        return "PARTIAL"
    return "PASS"
