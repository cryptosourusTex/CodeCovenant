"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.prediction                       ║
# ║ purpose:      Prediction → attribution loop. Defines the     ║
# ║               Predictor protocol with LLMPredictor and       ║
# ║               ScriptedPredictor implementations, plus the    ║
# ║               pure attribute() function that compares a      ║
# ║               prediction to actual gate outcomes.            ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - cpc, before_source, after_source for prediction          ║
# ║   - PredictionRecord and actual outcome for attribution      ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - PredictionRecord, AttributionRecord                      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never crash the gate; LLM failures yield an empty   ║
# ║     PredictionRecord with the error preserved                ║
# ║   - attribute() is a pure function with no I/O               ║
# ║   - Locked field set in PredictionRecord stays stable        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - prediction.expected_decision is one of merge|review|     ║
# ║     reject|unknown                                           ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - LLMPredictor spawns a subprocess via the LLMAdapter      ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not raise from predict() — return a record with the   ║
# ║     error captured                                            ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] degrade gracefully on every failure mode    ║
# ║   - [clarity] obvious record shapes                          ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       prediction                                     ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from code_covenant.llm import LLMAdapter, LLMError

_VALID_DECISIONS: frozenset[str] = frozenset(
    {"merge", "review", "reject", "unknown"}
)


@dataclass(frozen=True)
class PredictionRecord:
    """One engine's prediction about how the gate will receive a proposal."""

    expected_decision: str = "unknown"
    expected_delta: float | None = None
    expected_failure_mode: str = ""
    rationale: str = ""
    raw_response: str = ""
    error: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "expected_decision": self.expected_decision,
            "expected_delta": self.expected_delta,
            "expected_failure_mode": self.expected_failure_mode,
            "rationale": self.rationale,
            "error": self.error,
        }


@dataclass(frozen=True)
class AttributionRecord:
    """Comparison of a PredictionRecord to actual gate outcomes."""

    prediction_was_correct: bool
    predicted_decision: str
    actual_decision: str
    delta_assessment: str
    failure_mode_match: bool
    notes: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "prediction_was_correct": self.prediction_was_correct,
            "predicted_decision": self.predicted_decision,
            "actual_decision": self.actual_decision,
            "delta_assessment": self.delta_assessment,
            "failure_mode_match": self.failure_mode_match,
            "notes": self.notes,
        }


class Predictor(Protocol):
    """Anything that can return a PredictionRecord for a proposal."""

    name: str

    def predict(
        self, *, cpc: dict[str, Any], before_source: str, after_source: str
    ) -> PredictionRecord: ...


@dataclass
class LLMPredictor:
    """LLM-backed predictor; queries an LLMAdapter for a structured forecast."""

    llm: LLMAdapter
    name: str = "llm-predictor"

    def predict(
        self, *, cpc: dict[str, Any], before_source: str, after_source: str
    ) -> PredictionRecord:
        prompt = build_prediction_prompt(
            cpc=cpc, before_source=before_source, after_source=after_source
        )
        try:
            raw = self.llm.query(prompt)
        except LLMError as exc:
            return PredictionRecord(error=f"llm error: {exc}")
        except Exception as exc:  # noqa: BLE001
            return PredictionRecord(error=f"llm exception: {exc!r}")
        return parse_prediction_response(raw)


@dataclass
class ScriptedPredictor:
    """Predictor backed by a Python callable; intended for tests."""

    fn: Callable[[dict[str, Any], str, str], PredictionRecord]
    name: str = "scripted-predictor"

    def predict(
        self, *, cpc: dict[str, Any], before_source: str, after_source: str
    ) -> PredictionRecord:
        try:
            record = self.fn(cpc, before_source, after_source)
        except Exception as exc:  # noqa: BLE001
            return PredictionRecord(error=f"scripted predictor raised: {exc!r}")
        if not isinstance(record, PredictionRecord):
            return PredictionRecord(
                error="scripted predictor did not return PredictionRecord"
            )
        return record


def build_prediction_prompt(
    *, cpc: dict[str, Any], before_source: str, after_source: str
) -> str:
    """Render the prompt the LLM sees for one prediction call."""
    cpc_json = json.dumps(cpc, indent=2, sort_keys=True)
    return (
        "You are a code change outcome predictor. Given a CPC, the original "
        "code, and a proposed change, predict what the proposal gate will "
        "decide.\n\n"
        f"CPC:\n{cpc_json}\n\n"
        "Original:\n```python\n"
        f"{before_source}\n"
        "```\n\n"
        "Proposed:\n```python\n"
        f"{after_source}\n"
        "```\n\n"
        "Respond with a single JSON object on the first line and nothing "
        "else:\n"
        "{\"expected_decision\": \"merge|review|reject\", "
        "\"expected_delta\": <number or null>, "
        "\"expected_failure_mode\": \"<short string or empty>\", "
        "\"rationale\": \"<one sentence>\"}\n\n"
        "Decisions:\n"
        "- merge: clean change that preserves all constraints and improves "
        "something measurable.\n"
        "- review: legitimate but uncertain; needs human review (high risk, "
        "constraint relaxation, or unclear effect).\n"
        "- reject: violates a constraint, fails a test, or breaks behaviour.\n"
    )


def parse_prediction_response(response: str) -> PredictionRecord:
    """Pull a PredictionRecord out of an LLM response. Empty / malformed → empty record."""
    if not isinstance(response, str) or not response.strip():
        return PredictionRecord(error="empty response", raw_response=response or "")
    obj_text = _first_json_object(response)
    if obj_text is None:
        return PredictionRecord(
            error="no JSON object in response", raw_response=response
        )
    try:
        payload = json.loads(obj_text)
    except json.JSONDecodeError as exc:
        return PredictionRecord(
            error=f"JSON parse error: {exc}", raw_response=response
        )
    decision = str(payload.get("expected_decision", "unknown")).strip().lower()
    if decision not in _VALID_DECISIONS:
        decision = "unknown"
    delta = payload.get("expected_delta")
    delta_value: float | None = None
    if isinstance(delta, (int, float)):
        delta_value = float(delta)
    return PredictionRecord(
        expected_decision=decision,
        expected_delta=delta_value,
        expected_failure_mode=str(payload.get("expected_failure_mode", "")).strip(),
        rationale=str(payload.get("rationale", "")).strip(),
        raw_response=response,
    )


def _first_json_object(text: str) -> str | None:
    depth = 0
    start: int | None = None
    in_string = False
    escape = False
    for i, ch in enumerate(text):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth == 0:
                continue
            depth -= 1
            if depth == 0 and start is not None:
                return text[start : i + 1]
    return None
