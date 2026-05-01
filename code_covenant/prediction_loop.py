"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.prediction_loop                  ║
# ║ purpose:      Glue between the gate pipeline and the         ║
# ║               prediction layer: predict_or_skip,             ║
# ║               resolve_ledger_fields, and the pure attribute  ║
# ║               comparison. Imported by gate.pipeline so the   ║
# ║               orchestrator stays thin.                       ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Predictor (or None)                                      ║
# ║   - PredictionRecord and actual outcome                      ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - PredictionRecord | None                                  ║
# ║   - AttributionRecord                                        ║
# ║   - dict payloads for the ledger                             ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - attribute() is pure                                      ║
# ║   - predict_or_skip() must return None when predictor=None   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - When prediction is None, attribution is None             ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - predict_or_skip indirectly spawns a subprocess via the   ║
# ║     LLMPredictor                                             ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not couple this module to gate-specific types         ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] thin coordination layer                        ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       prediction                                     ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from typing import Any

from code_covenant.prediction import (
    AttributionRecord,
    PredictionRecord,
    Predictor,
)


def predict_or_skip(
    predictor: Predictor | None,
    cpc: dict[str, Any] | None,
    before_source: str,
    after_source: str,
) -> PredictionRecord | None:
    """Run the predictor if one is configured; otherwise return None."""
    if predictor is None:
        return None
    return predictor.predict(
        cpc=cpc or {},
        before_source=before_source,
        after_source=after_source,
    )


def resolve_ledger_fields(
    *,
    prediction: PredictionRecord | None,
    fallback_summary: dict[str, Any] | None,
    actual_decision: str,
    actual_reason: str,
    metric_after: dict[str, float],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Compute (prediction_summary_dict, attribution_summary_dict) for the ledger."""
    if prediction is None:
        if fallback_summary is not None:
            return dict(fallback_summary), None
        return None, None
    attribution = attribute(
        prediction=prediction,
        actual_decision=actual_decision,
        actual_failure_reason=actual_reason,
        metric_after=metric_after,
    )
    return prediction.as_dict(), attribution.as_dict()


def attribute(
    *,
    prediction: PredictionRecord,
    actual_decision: str,
    actual_failure_reason: str = "",
    metric_after: dict[str, float] | None = None,
) -> AttributionRecord:
    """Pure comparison: did the prediction match what the gate actually decided?"""
    decision_match = prediction.expected_decision == actual_decision
    delta_assessment = _assess_delta(prediction.expected_delta, metric_after)
    failure_mode_match = _failure_modes_match(
        expected=prediction.expected_failure_mode,
        actual_decision=actual_decision,
        actual_reason=actual_failure_reason,
    )
    return AttributionRecord(
        prediction_was_correct=decision_match,
        predicted_decision=prediction.expected_decision,
        actual_decision=actual_decision,
        delta_assessment=delta_assessment,
        failure_mode_match=failure_mode_match,
        notes=_compose_notes(
            prediction=prediction,
            actual_decision=actual_decision,
            actual_reason=actual_failure_reason,
        ),
    )


def _assess_delta(
    expected_delta: float | None, metric_after: dict[str, float] | None
) -> str:
    if expected_delta is None or not metric_after:
        return "no_data"
    return "recorded"


def _failure_modes_match(
    *, expected: str, actual_decision: str, actual_reason: str
) -> bool:
    if actual_decision == "merge":
        return not expected
    if not expected:
        return False
    expected_lower = expected.lower()
    reason_lower = actual_reason.lower()
    if expected_lower in reason_lower:
        return True
    return any(token in reason_lower for token in expected_lower.split() if len(token) > 3)


def _compose_notes(
    *, prediction: PredictionRecord, actual_decision: str, actual_reason: str
) -> str:
    parts: list[str] = []
    if prediction.error:
        parts.append(f"prediction error: {prediction.error}")
    if prediction.expected_decision == actual_decision:
        parts.append(f"decision matched ({actual_decision})")
    else:
        parts.append(
            f"predicted {prediction.expected_decision!r}, got {actual_decision!r}"
        )
    if actual_decision != "merge" and actual_reason:
        parts.append(f"actual reason: {actual_reason[:160]}")
    return "; ".join(parts)
