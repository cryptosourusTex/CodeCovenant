"""Tests for the fully-automated prediction → attribution loop."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from code_covenant.gate.ledger import read_ledger
from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.iterate.runner import IterationConfig, run_iteration
from code_covenant.llm import LLMError, ScriptedLLMAdapter
from code_covenant.portfolio.engines import ScriptedEngine
from code_covenant.prediction import (
    LLMPredictor,
    PredictionRecord,
    ScriptedPredictor,
    build_prediction_prompt,
    parse_prediction_response,
)
from code_covenant.prediction_loop import (
    attribute,
    predict_or_skip,
    resolve_ledger_fields,
)
from code_covenant.tools.iterate import main as iterate_main


def _cpc_block(module: str = "demo.mod") -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo transform.                                ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise.                                          ║
# ║ invariants:                                                  ║
# ║   - Deterministic.                                           ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change signature.                                 ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep it small                                  ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""
'''


# ---------------------------------------------------------------------------
# PredictionRecord + parsing
# ---------------------------------------------------------------------------


def test_parse_prediction_response_extracts_full_payload():
    raw = (
        "Sure, here's my prediction:\n"
        '{"expected_decision": "merge", "expected_delta": -5.0, '
        '"expected_failure_mode": "", "rationale": "looks safe"}\n'
    )
    record = parse_prediction_response(raw)
    assert record.expected_decision == "merge"
    assert record.expected_delta == -5.0
    assert record.expected_failure_mode == ""
    assert record.rationale == "looks safe"
    assert record.error == ""


def test_parse_prediction_response_normalises_unknown_decisions():
    raw = '{"expected_decision": "maybe", "rationale": "unsure"}'
    record = parse_prediction_response(raw)
    assert record.expected_decision == "unknown"


def test_parse_prediction_response_handles_no_json():
    record = parse_prediction_response("totally not json")
    assert record.expected_decision == "unknown"
    assert "no JSON object" in record.error


def test_parse_prediction_response_handles_empty():
    record = parse_prediction_response("")
    assert "empty" in record.error.lower()


def test_build_prediction_prompt_contains_required_sections():
    prompt = build_prediction_prompt(
        cpc={"module": "demo", "constraints": ["c1"]},
        before_source="def f(): return 1",
        after_source="def f(): return 1",
    )
    assert "demo" in prompt
    assert "Original" in prompt
    assert "Proposed" in prompt
    assert "expected_decision" in prompt


# ---------------------------------------------------------------------------
# LLMPredictor and ScriptedPredictor
# ---------------------------------------------------------------------------


def test_llm_predictor_round_trip():
    llm = ScriptedLLMAdapter(
        fn=lambda _p: '{"expected_decision": "merge", "rationale": "fine"}'
    )
    predictor = LLMPredictor(llm=llm)
    record = predictor.predict(
        cpc={"module": "demo"}, before_source="x", after_source="y"
    )
    assert record.expected_decision == "merge"
    assert record.rationale == "fine"


def test_llm_predictor_records_llm_error():
    def boom(_prompt: str) -> str:
        raise LLMError("offline")

    predictor = LLMPredictor(llm=ScriptedLLMAdapter(fn=boom))
    record = predictor.predict(
        cpc={"module": "demo"}, before_source="x", after_source="y"
    )
    assert "llm error" in record.error.lower()
    assert record.expected_decision == "unknown"


def test_scripted_predictor_returns_record():
    def fake_predict(cpc, before, after):
        return PredictionRecord(
            expected_decision="reject",
            expected_failure_mode="constraint",
            rationale="dropped a constraint",
        )

    predictor = ScriptedPredictor(fn=fake_predict)
    record = predictor.predict(cpc={"module": "demo"}, before_source="x", after_source="y")
    assert record.expected_decision == "reject"


def test_scripted_predictor_wraps_exceptions():
    def boom(_cpc, _before, _after):
        raise RuntimeError("bug")

    predictor = ScriptedPredictor(fn=boom)
    record = predictor.predict(cpc={}, before_source="", after_source="")
    assert "scripted predictor raised" in record.error


def test_scripted_predictor_rejects_non_record_return():
    predictor = ScriptedPredictor(fn=lambda *_a: "not a record")
    record = predictor.predict(cpc={}, before_source="", after_source="")
    assert "PredictionRecord" in record.error


# ---------------------------------------------------------------------------
# attribute()
# ---------------------------------------------------------------------------


def test_attribute_correct_when_decision_matches():
    prediction = PredictionRecord(expected_decision="merge", rationale="fine")
    record = attribute(prediction=prediction, actual_decision="merge")
    assert record.prediction_was_correct is True
    assert record.predicted_decision == "merge"
    assert record.actual_decision == "merge"
    assert "matched" in record.notes.lower()


def test_attribute_incorrect_on_decision_mismatch():
    prediction = PredictionRecord(expected_decision="merge", rationale="fine")
    record = attribute(
        prediction=prediction,
        actual_decision="reject",
        actual_failure_reason="compile gate failed",
    )
    assert record.prediction_was_correct is False
    assert "predicted 'merge', got 'reject'" in record.notes


def test_attribute_no_data_when_no_metric():
    prediction = PredictionRecord(expected_decision="merge", expected_delta=None)
    record = attribute(prediction=prediction, actual_decision="merge")
    assert record.delta_assessment == "no_data"


def test_attribute_recorded_when_metric_present():
    prediction = PredictionRecord(expected_decision="merge", expected_delta=-5.0)
    record = attribute(
        prediction=prediction,
        actual_decision="merge",
        metric_after={"speed_ms": 42.0},
    )
    assert record.delta_assessment == "recorded"


def test_attribute_failure_mode_match_when_keyword_appears():
    prediction = PredictionRecord(
        expected_decision="reject", expected_failure_mode="signature"
    )
    record = attribute(
        prediction=prediction,
        actual_decision="reject",
        actual_failure_reason="signature changed without updating callers",
    )
    assert record.failure_mode_match is True


def test_attribute_failure_mode_mismatch_when_no_keywords():
    prediction = PredictionRecord(
        expected_decision="reject", expected_failure_mode="benchmark regression"
    )
    record = attribute(
        prediction=prediction,
        actual_decision="reject",
        actual_failure_reason="constraint dropped",
    )
    assert record.failure_mode_match is False


# ---------------------------------------------------------------------------
# predict_or_skip + resolve_ledger_fields
# ---------------------------------------------------------------------------


def test_predict_or_skip_returns_none_without_predictor():
    assert predict_or_skip(None, {}, "x", "y") is None


def test_predict_or_skip_invokes_predictor():
    predictor = ScriptedPredictor(
        fn=lambda *_a: PredictionRecord(expected_decision="merge")
    )
    record = predict_or_skip(predictor, {"module": "m"}, "x", "y")
    assert record is not None
    assert record.expected_decision == "merge"


def test_resolve_ledger_fields_none_when_no_prediction_or_fallback():
    pred_dict, attr_dict = resolve_ledger_fields(
        prediction=None,
        fallback_summary=None,
        actual_decision="merge",
        actual_reason="",
        metric_after={},
    )
    assert pred_dict is None
    assert attr_dict is None


def test_resolve_ledger_fields_uses_fallback_when_no_predictor():
    pred_dict, attr_dict = resolve_ledger_fields(
        prediction=None,
        fallback_summary={"expected_delta": 5},
        actual_decision="merge",
        actual_reason="",
        metric_after={},
    )
    assert pred_dict == {"expected_delta": 5}
    assert attr_dict is None


def test_resolve_ledger_fields_returns_both_dicts_when_prediction_supplied():
    prediction = PredictionRecord(expected_decision="merge", rationale="ok")
    pred_dict, attr_dict = resolve_ledger_fields(
        prediction=prediction,
        fallback_summary=None,
        actual_decision="merge",
        actual_reason="",
        metric_after={},
    )
    assert pred_dict is not None and pred_dict["expected_decision"] == "merge"
    assert attr_dict is not None and attr_dict["prediction_was_correct"] is True


# ---------------------------------------------------------------------------
# Gate pipeline integration
# ---------------------------------------------------------------------------


def test_proposal_pipeline_populates_prediction_and_attribution(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_text(_cpc_block() + "def double(value):\n    return value * 2\n")
    after = target.read_text().replace("value * 2", "value + value")
    predictor = ScriptedPredictor(
        fn=lambda *_a: PredictionRecord(
            expected_decision="merge",
            expected_delta=-1.0,
            rationale="constant-time replacement",
        )
    )
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
        predictor=predictor,
    )
    evaluate_proposal(config)
    entries = [
        json.loads(line) for line in (tmp_path / "ledger.jsonl").read_text().splitlines()
        if line.strip()
    ]
    entry = entries[0]
    assert entry["prediction_summary"]["expected_decision"] == "merge"
    assert entry["attribution_summary"]["prediction_was_correct"] is True
    assert entry["attribution_summary"]["actual_decision"] == "merge"


def test_proposal_pipeline_records_wrong_prediction(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_text(_cpc_block() + "def double(value):\n    return value * 2\n")
    broken_after = target.read_text() + "def oops(:\n    pass\n"
    predictor = ScriptedPredictor(
        fn=lambda *_a: PredictionRecord(
            expected_decision="merge",
            rationale="should be safe",
        )
    )
    config = ProposalConfig(
        target_path=target,
        after_source=broken_after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
        predictor=predictor,
    )
    evaluate_proposal(config)
    entry = json.loads((tmp_path / "ledger.jsonl").read_text().splitlines()[0])
    assert entry["prediction_summary"]["expected_decision"] == "merge"
    assert entry["attribution_summary"]["prediction_was_correct"] is False
    assert entry["attribution_summary"]["actual_decision"] == "reject"


def test_proposal_pipeline_skips_when_predictor_is_none(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_text(_cpc_block() + "def double(value):\n    return value * 2\n")
    after = target.read_text().replace("value * 2", "value + value")
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
    )
    evaluate_proposal(config)
    entry = json.loads((tmp_path / "ledger.jsonl").read_text().splitlines()[0])
    # prediction_summary stays null (the Phase 11 placeholder).
    assert entry["prediction_summary"] is None
    assert entry["attribution_summary"] is None


# ---------------------------------------------------------------------------
# Iterate runner + CLI integration
# ---------------------------------------------------------------------------


def test_iterate_runner_threads_predictor(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_text(
        _cpc_block() + "def double(value):\n    return value * 2\n"
    )
    engine = ScriptedEngine(
        fn=lambda ctx: ctx.before_source.replace("value * 2", "value + value"),
        name="scripted",
        prompt_label="p1",
    )
    predictor = ScriptedPredictor(
        fn=lambda *_a: PredictionRecord(
            expected_decision="merge", rationale="safe rewrite"
        )
    )
    config = IterationConfig(
        target_path=target,
        engine=engine,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        max_attempts=1,
        merge_mode="auto",
        predictor=predictor,
    )
    run_iteration(config)
    entries = read_ledger(config.ledger_path)
    assert entries and entries[0]["prediction_summary"]["expected_decision"] == "merge"
    assert entries[0]["attribution_summary"]["prediction_was_correct"] is True


def test_iterate_cli_predictor_llm_command(tmp_path: Path, capsys):
    target = tmp_path / "target.py"
    target.write_text(
        _cpc_block() + "def double(value):\n    return value * 2\n"
    )
    optimizer = tmp_path / "opt.py"
    optimizer.write_text(
        "import argparse, pathlib\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "a = p.parse_args()\n"
        "src = pathlib.Path(a.before).read_text()\n"
        "src = src.replace('value * 2', 'value + value')\n"
        "pathlib.Path(a.after).write_text(src)\n"
    )
    # Mock predictor LLM: a Python one-liner that ignores stdin and prints
    # a fixed prediction JSON.
    predictor_cmd = (
        f"{sys.executable} -c \""
        "import sys; sys.stdin.read(); "
        "print('{\\\"expected_decision\\\": \\\"merge\\\", "
        "\\\"rationale\\\": \\\"safe\\\"}')\""
    )
    exit_code = iterate_main([
        str(target),
        "--engine", "shell",
        "--engine-command",
        f"{sys.executable} {optimizer} --before {{before}} --after {{after}}",
        "--proposals-dir", str(tmp_path / "proposals"),
        "--ledger", str(tmp_path / "ledger.jsonl"),
        "--max-attempts", "1",
        "--merge-mode", "auto",
        "--predictor-llm-command", predictor_cmd,
    ])
    captured = capsys.readouterr()
    assert exit_code == 0, captured.err
    entries = [
        json.loads(line)
        for line in (tmp_path / "ledger.jsonl").read_text().splitlines()
        if line.strip()
    ]
    assert entries and entries[0]["prediction_summary"]["expected_decision"] == "merge"
    assert entries[0]["attribution_summary"]["prediction_was_correct"] is True
