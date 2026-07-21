"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.improvement                 ║
# ║ purpose:      Improvement-aware merge gate. Compares a       ║
# ║               proposal's metric_after to the most recent     ║
# ║               merged baseline for the same module and        ║
# ║               returns a strict-Pareto verdict. Used by the   ║
# ║               proposal pipeline when require_metric_         ║
# ║               improvement is set.                            ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - candidate_metrics: dict[str, float]                      ║
# ║   - baseline_metrics: dict[str, float] | None                ║
# ║   - minimize: frozenset of metric names                      ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - ImprovementVerdict (improved + reason + payloads)        ║
# ║   - find_baseline_metrics returns prior merged metrics       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - First merge for a module always passes (no baseline)     ║
# ║   - Strict-Pareto: every shared metric same-or-better, at    ║
# ║     least one strictly better                                ║
# ║   - Must never raise on missing or malformed ledger data     ║
# ║   - No shared metrics → not improved (cannot compare)        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - improved=True iff strict Pareto holds OR no baseline     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - find_baseline_metrics reads ledger.jsonl                 ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not relax to "any-metric-better" without spec review  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] correct strict-Pareto comparison              ║
# ║   - [robustness] graceful when ledger has gaps               ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ImprovementVerdict:
    """Result of comparing a candidate's metrics against a baseline."""

    improved: bool
    reason: str
    baseline: dict[str, float] | None
    candidate: dict[str, float] | None


def find_baseline_metrics(
    ledger_path: Path,
    module: str,
    *,
    metric_field: str = "metric_after",
    fallback_field: str | None = None,
) -> dict[str, float] | None:
    """Return requested metrics from the most recent merged module entry."""
    if not ledger_path.exists():
        return None
    primary: dict[str, float] | None = None
    primary_ts = ""
    fallback: dict[str, float] | None = None
    fallback_ts = ""
    text = ledger_path.read_text(encoding="utf-8")
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        try:
            entry = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if entry.get("module") != module:
            continue
        if not entry.get("merged"):
            continue
        ts = str(entry.get("timestamp", ""))
        metrics = entry.get(metric_field)
        if isinstance(metrics, dict):
            if ts >= primary_ts:
                primary_ts = ts
                primary = {
                    key: float(value)
                    for key, value in metrics.items()
                    if isinstance(value, (int, float))
                }
            continue
        metrics = entry.get(fallback_field) if fallback_field is not None else None
        if isinstance(metrics, dict) and ts >= fallback_ts:
            fallback_ts = ts
            fallback = {
                key: float(value)
                for key, value in metrics.items()
                if isinstance(value, (int, float))
            }
    # The fallback exists only for ledgers written before the dedicated field.
    # Once any dedicated baseline exists, later utility-only entries must not
    # silently replace it with a different metric namespace.
    return primary if primary is not None else fallback


def evaluate_improvement(
    *,
    candidate_metrics: dict[str, float],
    baseline_metrics: dict[str, float] | None,
    minimize: frozenset[str] = frozenset(),
    required_metrics: frozenset[str] = frozenset(),
) -> ImprovementVerdict:
    """Strict-Pareto comparison of candidate vs baseline."""
    if not candidate_metrics:
        return ImprovementVerdict(
            improved=False,
            reason="candidate has no metric_after; cannot evaluate improvement",
            baseline=dict(baseline_metrics) if baseline_metrics is not None else None,
            candidate=None,
        )
    missing_candidate = required_metrics - set(candidate_metrics)
    if missing_candidate:
        return ImprovementVerdict(
            improved=False,
            reason=f"candidate missing required metrics: {sorted(missing_candidate)}",
            baseline=dict(baseline_metrics) if baseline_metrics is not None else None,
            candidate=dict(candidate_metrics) if candidate_metrics else None,
        )
    if any(not math.isfinite(float(value)) for value in candidate_metrics.values()):
        return ImprovementVerdict(
            improved=False,
            reason="candidate contains a non-finite metric",
            baseline=dict(baseline_metrics) if baseline_metrics is not None else None,
            candidate=dict(candidate_metrics),
        )
    if baseline_metrics is None:
        return ImprovementVerdict(
            improved=True,
            reason="no prior merge for this module; first merge sets baseline",
            baseline=None,
            candidate=dict(candidate_metrics) if candidate_metrics else None,
        )
    missing_baseline = required_metrics - set(baseline_metrics)
    if missing_baseline:
        return ImprovementVerdict(
            improved=False,
            reason=f"baseline missing required metrics: {sorted(missing_baseline)}",
            baseline=dict(baseline_metrics),
            candidate=dict(candidate_metrics) if candidate_metrics else None,
        )
    if any(not math.isfinite(float(value)) for value in baseline_metrics.values()):
        return ImprovementVerdict(
            improved=False,
            reason="baseline contains a non-finite metric",
            baseline=dict(baseline_metrics),
            candidate=dict(candidate_metrics) if candidate_metrics else None,
        )
    shared = required_metrics or (set(candidate_metrics) & set(baseline_metrics))
    if not shared:
        return ImprovementVerdict(
            improved=False,
            reason="no shared metrics between candidate and baseline",
            baseline=dict(baseline_metrics),
            candidate=dict(candidate_metrics),
        )
    strictly_better_anywhere = False
    for key in shared:
        cand = candidate_metrics[key]
        base = baseline_metrics[key]
        if key in minimize:
            if cand > base:
                return _regression(key, base, cand, baseline_metrics, candidate_metrics)
            if cand < base:
                strictly_better_anywhere = True
        else:
            if cand < base:
                return _regression(key, base, cand, baseline_metrics, candidate_metrics)
            if cand > base:
                strictly_better_anywhere = True
    if not strictly_better_anywhere:
        return ImprovementVerdict(
            improved=False,
            reason="all shared metrics tied; no strict improvement",
            baseline=dict(baseline_metrics),
            candidate=dict(candidate_metrics),
        )
    return ImprovementVerdict(
        improved=True,
        reason=f"strict Pareto improvement on {len(shared)} shared metric(s)",
        baseline=dict(baseline_metrics),
        candidate=dict(candidate_metrics),
    )


def _regression(
    key: str,
    base: float,
    cand: float,
    baseline_metrics: dict[str, float],
    candidate_metrics: dict[str, float],
) -> ImprovementVerdict:
    return ImprovementVerdict(
        improved=False,
        reason=f"metric {key!r} regressed: {base} -> {cand}",
        baseline=dict(baseline_metrics),
        candidate=dict(candidate_metrics),
    )
