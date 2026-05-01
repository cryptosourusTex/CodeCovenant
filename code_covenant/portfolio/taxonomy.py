"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.taxonomy               ║
# ║ purpose:      Classify a proposal outcome into a bounded set ║
# ║               of failure dimensions so the brief and heatmap ║
# ║               can group by comparable buckets instead of     ║
# ║               per-reason free text.                          ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - engine_result: EngineResult (may be None)                ║
# ║   - proposal_result dict: the gate outcome (may be None)     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[str] of dimension keys                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Every returned key must come from the known set          ║
# ║   - Must return [] when the proposal merged cleanly          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Deterministic for identical input                        ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add new dimensions without updating the brief     ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] stable, discoverable dimension keys            ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from typing import Any

FAILURE_DIMENSIONS: tuple[str, ...] = (
    "engine_error",
    "compile_fail",
    "test_fail",
    "benchmark_error",
    "after_cpc_invalid",
    "constraint_drop",
    "constraint_partial",
    "risk_blocked",
    "review_policy",
)


def classify_outcome(
    engine_ok: bool,
    engine_error: str,
    proposal_decision: str | None,
    metrics: dict[str, Any] | None,
    constraint_grades: list[dict[str, Any]] | None,
    risk_grade: str | None,
) -> list[str]:
    """Return the list of failure dimension keys that apply to an attempt."""
    if not engine_ok:
        return ["engine_error"] if engine_error else ["engine_error"]
    if proposal_decision is None:
        return ["engine_error"]
    if proposal_decision == "merge":
        return []
    dims: list[str] = []
    dims.extend(_gate_dimensions(metrics))
    dims.extend(_constraint_dimensions(constraint_grades))
    if proposal_decision == "review":
        dims.extend(_review_dimensions(risk_grade, constraint_grades))
    return sorted(set(dims))


def _gate_dimensions(metrics: dict[str, Any] | None) -> list[str]:
    if not metrics:
        return []
    dims: list[str] = []
    compile_info = metrics.get("compile") or {}
    if compile_info and not compile_info.get("ok", True):
        dims.append("compile_fail")
    test_info = metrics.get("test")
    if test_info and not test_info.get("ok", True):
        dims.append("test_fail")
    benchmark_info = metrics.get("benchmark")
    if benchmark_info and benchmark_info.get("error"):
        dims.append("benchmark_error")
    if metrics.get("after_validator_issues"):
        dims.append("after_cpc_invalid")
    return dims


def _constraint_dimensions(
    constraint_grades: list[dict[str, Any]] | None,
) -> list[str]:
    if not constraint_grades:
        return []
    dims: list[str] = []
    if any(g.get("grade") == "FAIL" for g in constraint_grades):
        dims.append("constraint_drop")
    if any(g.get("grade") == "PARTIAL" for g in constraint_grades):
        dims.append("constraint_partial")
    return dims


def _review_dimensions(
    risk_grade: str | None, constraint_grades: list[dict[str, Any]] | None
) -> list[str]:
    if risk_grade in ("high", "critical"):
        return ["risk_blocked"]
    if constraint_grades and any(
        g.get("grade") == "PARTIAL" for g in constraint_grades
    ):
        return []
    return ["review_policy"]
