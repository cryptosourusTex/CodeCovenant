"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.semantic                    ║
# ║ purpose:      LLM-driven semantic constraint grader. For     ║
# ║               each before-constraint, asks an LLMAdapter     ║
# ║               whether the after-source preserves it given    ║
# ║               the before-source as baseline. Returns the     ║
# ║               same ConstraintGrade shape as the literal      ║
# ║               grader so the rest of the pipeline is          ║
# ║               unchanged.                                     ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - before_source, after_source: str                         ║
# ║   - before_cpc: parsed CPC dict                              ║
# ║   - llm: LLMAdapter                                          ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[ConstraintGrade]                                    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never raise; LLM failures degrade to PARTIAL with   ║
# ║     a rationale describing the failure                       ║
# ║   - Must emit one grade per before-constraint                ║
# ║   - Must accept any well-formed JSON the LLM returns; reject ║
# ║     unknown grade strings as PARTIAL with a parse-error      ║
# ║     rationale                                                ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output length equals len(before_constraints)             ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Issues one LLM query per constraint                      ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not promote PARTIAL to PASS on parse failure          ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] every failure mode lands in a grade         ║
# ║   - [clarity] consistent ConstraintGrade shape               ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
import re
from typing import Any

from code_covenant.gate.grading import ConstraintGrade
from code_covenant.llm import LLMAdapter, LLMError

_VALID_GRADES: frozenset[str] = frozenset({"PASS", "PARTIAL", "FAIL"})


def semantic_grade_constraints(
    *,
    before_source: str,
    after_source: str,
    before_cpc: dict[str, Any] | None,
    llm: LLMAdapter,
) -> list[ConstraintGrade]:
    """Grade every before-constraint against the after-source via LLM."""
    if before_cpc is None:
        return [ConstraintGrade("<no CPC>", "FAIL", "before CPC missing")]
    constraints = list(before_cpc.get("constraints", []))
    grades: list[ConstraintGrade] = []
    for constraint in constraints:
        grades.append(
            _grade_one(constraint, before_source, after_source, llm)
        )
    return grades


def build_grading_prompt(
    *, constraint: str, before_source: str, after_source: str
) -> str:
    """Render the prompt sent to the LLM for one constraint."""
    return (
        "You are a constraint preservation grader. Given a code change and a "
        "constraint that the change must preserve, decide whether the "
        "constraint still holds.\n\n"
        f"Constraint: {constraint}\n\n"
        "Original code:\n```python\n"
        f"{before_source}\n"
        "```\n\n"
        "Proposed code:\n```python\n"
        f"{after_source}\n"
        "```\n\n"
        "Respond with a single JSON object on the first line of your "
        "response and nothing else:\n"
        "{\"grade\": \"PASS|PARTIAL|FAIL\", \"rationale\": \"...\"}\n\n"
        "Grades:\n"
        "- PASS: the constraint is fully preserved by the proposed code.\n"
        "- PARTIAL: the constraint holds for the primary path but edge-case "
        "behavior may have changed; needs human review.\n"
        "- FAIL: the constraint is violated, or you cannot determine that "
        "it still holds.\n"
    )


def parse_grading_response(response: str) -> tuple[str, str]:
    """Pull (grade, rationale) out of the LLM's JSON response."""
    if not isinstance(response, str) or not response.strip():
        return "PARTIAL", "empty LLM response"
    match = _first_json_object(response)
    if match is None:
        return "PARTIAL", f"no JSON object in response: {response[:120]!r}"
    try:
        payload = json.loads(match)
    except json.JSONDecodeError as exc:
        return "PARTIAL", f"JSON parse error: {exc}"
    grade = str(payload.get("grade", "")).upper().strip()
    rationale = str(payload.get("rationale", "")).strip()
    if grade not in _VALID_GRADES:
        return "PARTIAL", f"unknown grade {grade!r}; original rationale: {rationale}"
    return grade, rationale or "(no rationale supplied)"


def _grade_one(
    constraint: str,
    before_source: str,
    after_source: str,
    llm: LLMAdapter,
) -> ConstraintGrade:
    prompt = build_grading_prompt(
        constraint=constraint,
        before_source=before_source,
        after_source=after_source,
    )
    try:
        response = llm.query(prompt)
    except LLMError as exc:
        return ConstraintGrade(constraint, "PARTIAL", f"llm error: {exc}")
    except Exception as exc:  # noqa: BLE001
        return ConstraintGrade(constraint, "PARTIAL", f"llm exception: {exc!r}")
    grade, rationale = parse_grading_response(response)
    return ConstraintGrade(constraint, grade, rationale)


_JSON_OBJ_RE = re.compile(r"\{[^{}]*\}", re.DOTALL)


def _first_json_object(text: str) -> str | None:
    """Return the first balanced top-level JSON object found in text."""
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
