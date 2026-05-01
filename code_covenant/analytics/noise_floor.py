"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.analytics.noise_floor            ║
# ║ purpose:      Decide whether a measured improvement is real  ║
# ║               or within the noise floor. Given a list of     ║
# ║               baseline samples and candidate samples, emits  ║
# ║               a STRONG_KEEP / KEEP / MARGINAL_RETEST /       ║
# ║               DISCARD verdict with supporting statistics.    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - baseline_samples: list[float]                            ║
# ║   - candidate_samples: list[float]                           ║
# ║   - optional minimize flag (True when smaller is better)     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - NoiseFloorVerdict dataclass                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never raise on empty or single-sample inputs        ║
# ║   - Verdict strings must match the spec vocabulary           ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - verdict is one of STRONG_KEEP, KEEP, MARGINAL_RETEST,    ║
# ║     DISCARD                                                  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not widen the verdict vocabulary without spec review  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] conservative defaults                       ║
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

import statistics
from dataclasses import dataclass

VERDICT_STRONG_KEEP = "STRONG_KEEP"
VERDICT_KEEP = "KEEP"
VERDICT_MARGINAL_RETEST = "MARGINAL_RETEST"
VERDICT_DISCARD = "DISCARD"
VERDICT_INSUFFICIENT = "INSUFFICIENT_DATA"


@dataclass(frozen=True)
class NoiseFloorVerdict:
    """Outcome of comparing a baseline set of samples to a candidate set."""

    verdict: str
    baseline_mean: float
    candidate_mean: float
    baseline_stddev: float
    candidate_stddev: float
    delta: float
    confidence: float
    samples: int


def evaluate_noise_floor(
    baseline_samples: list[float],
    candidate_samples: list[float],
    *,
    minimize: bool = False,
    strong_threshold: float = 3.0,
    marginal_threshold: float = 1.0,
) -> NoiseFloorVerdict:
    """Return a NoiseFloorVerdict comparing candidate against baseline.

    Deltas are expressed as (candidate_mean - baseline_mean). When minimize=True
    a negative delta is an improvement and thresholds flip accordingly.
    """
    if not baseline_samples or not candidate_samples:
        return NoiseFloorVerdict(
            verdict=VERDICT_INSUFFICIENT,
            baseline_mean=_safe_mean(baseline_samples),
            candidate_mean=_safe_mean(candidate_samples),
            baseline_stddev=_safe_stdev(baseline_samples),
            candidate_stddev=_safe_stdev(candidate_samples),
            delta=0.0,
            confidence=0.0,
            samples=len(baseline_samples) + len(candidate_samples),
        )
    baseline_mean = statistics.fmean(baseline_samples)
    candidate_mean = statistics.fmean(candidate_samples)
    baseline_stddev = _safe_stdev(baseline_samples)
    candidate_stddev = _safe_stdev(candidate_samples)
    delta = candidate_mean - baseline_mean
    improvement = -delta if minimize else delta
    noise = max(baseline_stddev, candidate_stddev, 1e-9)
    ratio = improvement / noise
    confidence = min(1.0, max(0.0, ratio / strong_threshold))
    verdict = _classify_ratio(ratio, strong_threshold, marginal_threshold)
    return NoiseFloorVerdict(
        verdict=verdict,
        baseline_mean=baseline_mean,
        candidate_mean=candidate_mean,
        baseline_stddev=baseline_stddev,
        candidate_stddev=candidate_stddev,
        delta=delta,
        confidence=confidence,
        samples=len(baseline_samples) + len(candidate_samples),
    )


def _classify_ratio(
    ratio: float, strong: float, marginal: float
) -> str:
    if ratio >= strong:
        return VERDICT_STRONG_KEEP
    if ratio >= marginal:
        return VERDICT_KEEP
    if ratio > 0:
        return VERDICT_MARGINAL_RETEST
    return VERDICT_DISCARD


def _safe_mean(samples: list[float]) -> float:
    if not samples:
        return 0.0
    return statistics.fmean(samples)


def _safe_stdev(samples: list[float]) -> float:
    if len(samples) < 2:
        return 0.0
    return statistics.pstdev(samples)
