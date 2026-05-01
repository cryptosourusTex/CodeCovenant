"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.analytics.pareto                 ║
# ║ purpose:      Compute the Pareto frontier across a set of    ║
# ║               proposals. Each proposal contributes a dict of ║
# ║               metric readings; a proposal dominates another  ║
# ║               when every metric is at least as good and at   ║
# ║               least one is strictly better.                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - points: list[(proposal_id, dict[metric -> value])]       ║
# ║   - minimize: frozenset of metric names where smaller wins   ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[ParetoPoint] with dominates/dominated_by lists      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must handle missing metrics by treating them as neutral  ║
# ║     ties for both points                                     ║
# ║   - Must never raise on empty input                          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - on_frontier==True iff dominated_by is empty              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change the dominance definition without review    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] correct Pareto dominance                      ║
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

from dataclasses import dataclass, field


@dataclass
class ParetoPoint:
    """A proposal with its metrics and its dominance relations."""

    proposal_id: str
    metrics: dict[str, float]
    dominates: list[str] = field(default_factory=list)
    dominated_by: list[str] = field(default_factory=list)
    on_frontier: bool = True


def compute_pareto_frontier(
    points: list[tuple[str, dict[str, float]]],
    *,
    minimize: frozenset[str] = frozenset(),
) -> list[ParetoPoint]:
    """Return one ParetoPoint per input point with dominance relations filled in."""
    records: list[ParetoPoint] = [
        ParetoPoint(proposal_id=pid, metrics=dict(metrics))
        for pid, metrics in points
    ]
    for i, lhs in enumerate(records):
        for j, rhs in enumerate(records):
            if i == j:
                continue
            if _dominates(lhs.metrics, rhs.metrics, minimize=minimize):
                lhs.dominates.append(rhs.proposal_id)
                rhs.dominated_by.append(lhs.proposal_id)
    for record in records:
        record.on_frontier = not record.dominated_by
    return records


def frontier_only(records: list[ParetoPoint]) -> list[ParetoPoint]:
    """Filter to just the non-dominated points."""
    return [p for p in records if p.on_frontier]


def _dominates(
    lhs: dict[str, float],
    rhs: dict[str, float],
    *,
    minimize: frozenset[str],
) -> bool:
    shared = set(lhs) & set(rhs)
    if not shared:
        return False
    strictly_better_somewhere = False
    for key in shared:
        left = lhs[key]
        right = rhs[key]
        if key in minimize:
            if left > right:
                return False
            if left < right:
                strictly_better_somewhere = True
        else:
            if left < right:
                return False
            if left > right:
                strictly_better_somewhere = True
    return strictly_better_somewhere
