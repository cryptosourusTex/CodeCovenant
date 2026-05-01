"""Tests for LLM adapter, semantic constraint grader, and CPC refiner."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from code_covenant.gate.grading import select_grades
from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.gate.semantic import (
    build_grading_prompt,
    parse_grading_response,
    semantic_grade_constraints,
)
from code_covenant.llm import (
    LLMError,
    ScriptedLLMAdapter,
    ShellLLMAdapter,
)
from code_covenant.refine import (
    build_refinement_prompt,
    merge_refinement,
    parse_refinement_response,
    refine_cpc,
)
from code_covenant.tools.refine import main as refine_main


# ---------------------------------------------------------------------------
# LLM adapters
# ---------------------------------------------------------------------------


def test_shell_llm_adapter_round_trip():
    adapter = ShellLLMAdapter(
        command_template=f"{sys.executable} -c \"import sys; sys.stdout.write(sys.stdin.read())\""
    )
    response = adapter.query("hello world")
    assert response == "hello world"


def test_shell_llm_adapter_raises_on_empty_template():
    with pytest.raises(LLMError):
        ShellLLMAdapter(command_template="").query("anything")


def test_shell_llm_adapter_raises_on_nonzero_exit():
    adapter = ShellLLMAdapter(
        command_template=f"{sys.executable} -c \"import sys; sys.exit(2)\""
    )
    with pytest.raises(LLMError):
        adapter.query("anything")


def test_shell_llm_adapter_raises_on_missing_command():
    adapter = ShellLLMAdapter(command_template="__definitely_not_a_command__")
    with pytest.raises(LLMError):
        adapter.query("hi")


def test_shell_llm_adapter_raises_on_unparseable_command():
    with pytest.raises(LLMError):
        ShellLLMAdapter(command_template='echo "unterminated').query("hi")


def test_scripted_llm_adapter_returns_string():
    adapter = ScriptedLLMAdapter(fn=lambda prompt: f"got:{prompt[:5]}")
    assert adapter.query("hello") == "got:hello"


def test_scripted_llm_adapter_wraps_exceptions():
    def boom(_prompt):
        raise RuntimeError("nope")

    adapter = ScriptedLLMAdapter(fn=boom)
    with pytest.raises(LLMError):
        adapter.query("hi")


def test_scripted_llm_adapter_rejects_non_string_output():
    adapter = ScriptedLLMAdapter(fn=lambda _prompt: 42)
    with pytest.raises(LLMError):
        adapter.query("hi")


# ---------------------------------------------------------------------------
# Semantic constraint grader
# ---------------------------------------------------------------------------


def _cpc(constraints: list[str]) -> dict:
    return {"module": "demo.mod", "constraints": list(constraints)}


def test_semantic_grade_pass_when_llm_says_pass():
    llm = ScriptedLLMAdapter(
        fn=lambda _p: '{"grade": "PASS", "rationale": "preserved"}'
    )
    grades = semantic_grade_constraints(
        before_source="x", after_source="y",
        before_cpc=_cpc(["c1"]),
        llm=llm,
    )
    assert len(grades) == 1
    assert grades[0].grade == "PASS"
    assert grades[0].reason == "preserved"


def test_semantic_grade_fail_routes_through():
    llm = ScriptedLLMAdapter(
        fn=lambda _p: '{"grade": "FAIL", "rationale": "broke it"}'
    )
    grades = semantic_grade_constraints(
        before_source="x", after_source="y",
        before_cpc=_cpc(["c1"]),
        llm=llm,
    )
    assert grades[0].grade == "FAIL"


def test_semantic_grade_handles_llm_error_as_partial():
    def boom(_prompt):
        raise LLMError("network down")

    llm = ScriptedLLMAdapter(fn=boom)
    grades = semantic_grade_constraints(
        before_source="x", after_source="y",
        before_cpc=_cpc(["c1"]),
        llm=llm,
    )
    assert grades[0].grade == "PARTIAL"
    assert "llm error" in grades[0].reason.lower()


def test_semantic_grade_partial_on_unknown_grade_string():
    llm = ScriptedLLMAdapter(
        fn=lambda _p: '{"grade": "MAYBE", "rationale": "not sure"}'
    )
    grades = semantic_grade_constraints(
        before_source="x", after_source="y",
        before_cpc=_cpc(["c1"]),
        llm=llm,
    )
    assert grades[0].grade == "PARTIAL"


def test_semantic_grade_partial_when_response_has_no_json():
    llm = ScriptedLLMAdapter(fn=lambda _p: "totally not json")
    grades = semantic_grade_constraints(
        before_source="x", after_source="y",
        before_cpc=_cpc(["c1"]),
        llm=llm,
    )
    assert grades[0].grade == "PARTIAL"


def test_semantic_grade_when_before_cpc_missing():
    llm = ScriptedLLMAdapter(fn=lambda _p: '{"grade": "PASS"}')
    grades = semantic_grade_constraints(
        before_source="x", after_source="y", before_cpc=None, llm=llm
    )
    assert grades[0].grade == "FAIL"


def test_semantic_grade_one_per_constraint():
    constraints = ["c1", "c2", "c3"]
    seen = []

    def llm_fn(prompt: str) -> str:
        seen.append(prompt)
        return '{"grade": "PASS", "rationale": "ok"}'

    grades = semantic_grade_constraints(
        before_source="b", after_source="a",
        before_cpc=_cpc(constraints),
        llm=ScriptedLLMAdapter(fn=llm_fn),
    )
    assert len(grades) == 3
    assert len(seen) == 3


def test_grading_prompt_contains_required_pieces():
    prompt = build_grading_prompt(
        constraint="must not raise",
        before_source="def f(): return 1",
        after_source="def f(): return 1",
    )
    assert "must not raise" in prompt
    assert "Original code" in prompt
    assert "Proposed code" in prompt
    assert "PASS" in prompt and "PARTIAL" in prompt and "FAIL" in prompt


def test_parse_grading_response_strips_chatter():
    response = "Here is my answer:\n\n{\"grade\": \"PASS\", \"rationale\": \"fine\"}\n"
    grade, rationale = parse_grading_response(response)
    assert grade == "PASS"
    assert rationale == "fine"


# ---------------------------------------------------------------------------
# select_grades dispatcher
# ---------------------------------------------------------------------------


def test_select_grades_uses_literal_when_no_llm():
    grades = select_grades(
        before_source="x", after_source="y",
        before_cpc=_cpc(["a", "b"]),
        after_cpc=_cpc(["a", "b"]),
        semantic_grader=None,
    )
    assert all(g.grade == "PASS" for g in grades)


def test_select_grades_uses_semantic_when_llm_provided():
    llm = ScriptedLLMAdapter(
        fn=lambda _p: '{"grade": "FAIL", "rationale": "broken"}'
    )
    grades = select_grades(
        before_source="x", after_source="y",
        before_cpc=_cpc(["a"]),
        after_cpc=_cpc(["a"]),
        semantic_grader=llm,
    )
    # literal would say PASS; semantic says FAIL.
    assert grades[0].grade == "FAIL"


# ---------------------------------------------------------------------------
# Gate pipeline integration
# ---------------------------------------------------------------------------


def _cpc_block(module: str = "demo.mod") -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo.                                          ║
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


def test_proposal_pipeline_uses_semantic_grader_when_set(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_text(_cpc_block() + "def double(value):\n    return value * 2\n")
    after = target.read_text().replace("value * 2", "value + value")
    llm = ScriptedLLMAdapter(
        fn=lambda _p: '{"grade": "FAIL", "rationale": "semantic veto"}'
    )
    config = ProposalConfig(
        target_path=target,
        after_source=after,
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        merge_mode="auto",
        semantic_grader=llm,
    )
    result = evaluate_proposal(config)
    assert result.decision == "reject"
    assert any(g["grade"] == "FAIL" for g in result.constraint_grades)


# ---------------------------------------------------------------------------
# CPC refiner
# ---------------------------------------------------------------------------


def _draft_cpc() -> dict:
    return {
        "module": "demo.mod",
        "purpose": "Implements the demo module.",
        "inputs": ["value: int"],
        "outputs": ["result: int"],
        "constraints": ["Must preserve existing observable behavior."],
        "invariants": ["Signature stable."],
        "side_effects": ["None"],
        "forbidden_changes": ["Do not change signature."],
        "optimization_targets": ["[clarity] keep it small"],
        "risk_level": "low",
        "authority": "draft",
        "source_basis": "implementation_draft",
        "language": "python",
        "cohort": "demo",
        "super_cohort": "demo_suite",
    }


def test_parse_refinement_response_strips_chatter():
    raw = (
        "Sure, here's my refinement:\n"
        '{"purpose": "Compute twice the input.", "risk_level": "low"}\n'
        "Hope that helps!"
    )
    payload = parse_refinement_response(raw)
    assert payload == {
        "purpose": "Compute twice the input.",
        "risk_level": "low",
    }


def test_parse_refinement_response_drops_locked_fields():
    raw = '{"module": "trying-to-rename", "purpose": "ok"}'
    payload = parse_refinement_response(raw)
    assert "module" not in payload
    assert payload == {"purpose": "ok"}


def test_parse_refinement_response_rejects_placeholders():
    raw = '{"purpose": "TBD", "risk_level": "low"}'
    payload = parse_refinement_response(raw)
    assert "purpose" not in payload
    assert payload == {"risk_level": "low"}


def test_merge_refinement_only_touches_editable():
    original = _draft_cpc()
    merged = merge_refinement(
        original, {"purpose": "Better.", "module": "should-be-ignored"}
    )
    assert merged["purpose"] == "Better."
    assert merged["module"] == original["module"]
    # Original unchanged.
    assert original["purpose"] != "Better."


def test_refine_cpc_round_trip(tmp_path: Path):
    cpc = _draft_cpc()
    response = '{"purpose": "Compute double of an int.", "risk_level": "low"}'
    llm = ScriptedLLMAdapter(fn=lambda _p: response)
    result = refine_cpc(cpc=cpc, source="def double(v): return v*2", llm=llm)
    assert result.error == ""
    assert result.cpc["purpose"] == "Compute double of an int."
    assert result.changes["purpose"] == "Compute double of an int."
    assert result.issues == []


def test_refine_cpc_handles_llm_error():
    def boom(_prompt):
        raise LLMError("offline")

    llm = ScriptedLLMAdapter(fn=boom)
    result = refine_cpc(cpc=_draft_cpc(), source="x", llm=llm)
    assert "llm error" in result.error.lower()
    assert result.cpc == _draft_cpc()  # unchanged
    assert result.changes == {}


def test_refine_cpc_handles_empty_response():
    llm = ScriptedLLMAdapter(fn=lambda _p: "{}")
    result = refine_cpc(cpc=_draft_cpc(), source="x", llm=llm)
    assert result.changes == {}
    assert result.cpc == _draft_cpc()


def test_build_refinement_prompt_includes_cpc_and_source():
    prompt = build_refinement_prompt(cpc=_draft_cpc(), source="def double(v): return v*2")
    assert "demo.mod" in prompt
    assert "double" in prompt
    assert "Editable fields" in prompt


# ---------------------------------------------------------------------------
# refine CLI
# ---------------------------------------------------------------------------


def _seed_target_with_cpc(tmp_path: Path) -> Path:
    target = tmp_path / "target.py"
    target.write_text(_cpc_block() + "def double(v): return v * 2\n")
    return target


def test_refine_cli_writes_merged_cpc(tmp_path: Path, capsys):
    target = _seed_target_with_cpc(tmp_path)
    # Mock LLM: a Python one-liner that prints a refinement JSON.
    llm_cmd = (
        f"{sys.executable} -c "
        "\"import sys; sys.stdin.read(); "
        "print('{\\\"purpose\\\": \\\"Compute double of an int.\\\"}')\""
    )
    out_path = tmp_path / "refined.json"
    exit_code = refine_main([
        str(target),
        "--llm-command", llm_cmd,
        "--output", str(out_path),
    ])
    captured = capsys.readouterr()
    assert exit_code == 0, captured.err
    payload = json.loads(out_path.read_text())
    assert payload["purpose"] == "Compute double of an int."
    assert payload["module"] == "demo.mod"


def test_refine_cli_changes_only_emits_just_changes(tmp_path: Path, capsys):
    target = _seed_target_with_cpc(tmp_path)
    llm_cmd = (
        f"{sys.executable} -c "
        "\"import sys; sys.stdin.read(); "
        "print('{\\\"purpose\\\": \\\"Refined.\\\"}')\""
    )
    exit_code = refine_main([
        str(target),
        "--llm-command", llm_cmd,
        "--changes-only",
    ])
    captured = capsys.readouterr()
    assert exit_code == 0
    payload = json.loads(captured.out)
    assert payload == {"purpose": "Refined."}


def test_refine_cli_returns_two_when_source_missing(tmp_path: Path, capsys):
    exit_code = refine_main([
        str(tmp_path / "nope.py"),
        "--llm-command", "echo {}",
    ])
    assert exit_code == 2


def test_refine_cli_returns_two_when_no_cpc(tmp_path: Path, capsys):
    target = tmp_path / "no_cpc.py"
    target.write_text("def f(): pass\n")
    exit_code = refine_main([
        str(target),
        "--llm-command", "echo {}",
    ])
    assert exit_code == 2
    captured = capsys.readouterr()
    assert "no CPC" in captured.err
