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
    ledger_path: Path, module: str
) -> dict[str, float] | None:
    """Return metric_after of the most recent merged ledger entry for module."""
    if not ledger_path.exists():
        return None
    most_recent: dict[str, float] | None = None
    most_recent_ts: str = ""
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
        metrics = entry.get("metric_after")
        if not isinstance(metrics, dict):
            continue
        ts = str(entry.get("timestamp", ""))
        if ts >= most_recent_ts:
            most_recent_ts = ts
            most_recent = {
                k: float(v)
                for k, v in metrics.items()
                if isinstance(v, (int, float))
            }
    return most_recent


def evaluate_improvement(
    *,
    candidate_metrics: dict[str, float],
    baseline_metrics: dict[str, float] | None,
    minimize: frozenset[str] = frozenset(),
) -> ImprovementVerdict:
    """Strict-Pareto comparison of candidate vs baseline."""
    if baseline_metrics is None:
        return ImprovementVerdict(
            improved=True,
            reason="no prior merge for this module; first merge sets baseline",
            baseline=None,
            candidate=dict(candidate_metrics) if candidate_metrics else None,
        )
    if not candidate_metrics:
        return ImprovementVerdict(
            improved=False,
            reason="candidate has no metric_after; cannot evaluate improvement",
            baseline=dict(baseline_metrics),
            candidate=None,
        )
    shared = set(candidate_metrics) & set(baseline_metrics)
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
