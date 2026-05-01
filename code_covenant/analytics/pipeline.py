"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.analytics.pipeline               ║
# ║ purpose:      Read a ledger.jsonl, run every Phase 11        ║
# ║               analyzer, and write the four artifacts to the  ║
# ║               output directory. Pure post-hoc analysis; the  ║
# ║               ledger is read once and never mutated.         ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - ledger_path: Path                                        ║
# ║   - output_dir: Path                                         ║
# ║   - known_targets (optional) to enable Survey recommendations║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - AnalyticsResult summarising paths and aggregates         ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never write back into ledger_path                   ║
# ║   - Must produce every artifact even with empty input        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Artifact paths exist when the function returns normally  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads ledger.jsonl                                       ║
# ║   - Writes artifacts under output_dir                        ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not couple this module to live gate runs              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one clean post-hoc pipeline                    ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       analytics                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from code_covenant.analytics.artifacts import (
    build_engine_comparison,
    write_engine_comparison,
    write_noise_floor_report,
    write_pareto_frontier,
    write_recommended_next_run,
)
from code_covenant.analytics.noise_floor import (
    NoiseFloorVerdict,
    evaluate_noise_floor,
)
from code_covenant.analytics.pareto import (
    ParetoPoint,
    compute_pareto_frontier,
)
from code_covenant.analytics.recommendations import (
    NextRunRecommendation,
    decide_next_run,
)
from code_covenant.gate.ledger import read_ledger


@dataclass
class AnalyticsResult:
    """Paths and summary returned by run_analytics."""

    engine_comparison_path: Path
    pareto_frontier_path: Path
    noise_floor_path: Path
    recommended_next_run_path: Path
    recommendation: NextRunRecommendation
    pareto_points: list[ParetoPoint]
    noise_verdicts: dict[str, NoiseFloorVerdict]
    engine_summary: dict[str, Any]
    total_entries: int


def run_analytics(
    ledger_path: Path,
    output_dir: Path,
    *,
    known_targets: set[str] | None = None,
    minimize_metrics: frozenset[str] = frozenset(),
) -> AnalyticsResult:
    """Build every Phase 11 artifact from a ledger at ledger_path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    ledger = read_ledger(ledger_path)
    engine_path = write_engine_comparison(ledger, output_dir)
    pareto_points = _pareto_points_from_ledger(ledger, minimize=minimize_metrics)
    pareto_path = write_pareto_frontier(pareto_points, output_dir)
    noise_verdicts = _noise_floor_per_metric(ledger)
    noise_path = write_noise_floor_report(noise_verdicts, output_dir)
    recommendation = decide_next_run(ledger, known_targets=known_targets)
    rec_path = write_recommended_next_run(recommendation, output_dir)
    return AnalyticsResult(
        engine_comparison_path=engine_path,
        pareto_frontier_path=pareto_path,
        noise_floor_path=noise_path,
        recommended_next_run_path=rec_path,
        recommendation=recommendation,
        pareto_points=pareto_points,
        noise_verdicts=noise_verdicts,
        engine_summary=build_engine_comparison(ledger),
        total_entries=len(ledger),
    )


def _pareto_points_from_ledger(
    ledger: list[dict[str, Any]], *, minimize: frozenset[str]
) -> list[ParetoPoint]:
    """Build Pareto points from MERGED ledger entries only.

    The Pareto frontier represents production-merged candidates, so review-
    only or rejected proposals are intentionally excluded. A run that never
    merges (e.g. ``--merge-mode review`` portfolio passes) produces an empty
    frontier — that is by design, not a bug. Run at least one proposal under
    ``merge_mode="auto"`` (or in a Piranha sandbox) before expecting Pareto
    output.
    """
    collected: list[tuple[str, dict[str, float]]] = []
    for row in ledger:
        if not row.get("merged"):
            continue
        proposal_id = row.get("proposal_id")
        metrics = row.get("metric_after")
        if not isinstance(proposal_id, str):
            continue
        if not isinstance(metrics, dict):
            continue
        numeric = {k: float(v) for k, v in metrics.items() if isinstance(v, (int, float))}
        if numeric:
            collected.append((proposal_id, numeric))
    return compute_pareto_frontier(collected, minimize=minimize)


def _noise_floor_per_metric(
    ledger: list[dict[str, Any]],
) -> dict[str, NoiseFloorVerdict]:
    """Split samples into chronological halves per metric and emit a verdict per metric."""
    by_metric: dict[str, list[float]] = {}
    for row in ledger:
        metrics = row.get("metric_after")
        if not isinstance(metrics, dict):
            continue
        for name, value in metrics.items():
            if isinstance(value, (int, float)):
                by_metric.setdefault(name, []).append(float(value))
    verdicts: dict[str, NoiseFloorVerdict] = {}
    for name, samples in by_metric.items():
        if len(samples) < 2:
            continue
        half = max(1, len(samples) // 2)
        baseline = samples[:half]
        candidate = samples[half:]
        verdicts[name] = evaluate_noise_floor(baseline, candidate)
    return verdicts
