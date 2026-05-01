"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.refine                           ║
# ║ purpose:      LLM-driven CPC refinement. Given a draft CPC   ║
# ║               dict and the source it describes, asks an      ║
# ║               LLMAdapter to propose more specific or         ║
# ║               accurate values for the editable fields, then  ║
# ║               merges the response onto the draft and         ║
# ║               re-validates.                                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - cpc: dict (the draft to refine)                          ║
# ║   - source: str (the code the CPC describes)                 ║
# ║   - llm: LLMAdapter                                          ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - dict: a new CPC dict with refined fields                 ║
# ║   - list[ValidationIssue]: any validator complaints          ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never mutate the input cpc dict                     ║
# ║   - Must never modify locked fields (module, language,       ║
# ║     authority, source_basis, cohort, super_cohort)           ║
# ║   - Must reject placeholder strings in refinement output     ║
# ║   - Must tolerate malformed LLM responses without raising    ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - The refined CPC has at least every field of the input    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Issues one LLM query per refine call                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not allow refinement of locked fields                 ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] only refine when the LLM proposes valid       ║
# ║     content                                                  ║
# ║   - [robustness] safe defaults on parse failure              ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       refine                                         ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from code_covenant.contracts.model import is_placeholder
from code_covenant.contracts.validator import ValidationIssue, validate_cpc
from code_covenant.llm import LLMAdapter, LLMError

_LOCKED_FIELDS: frozenset[str] = frozenset(
    {"module", "language", "authority", "source_basis", "cohort", "super_cohort"}
)

_REFINEABLE_FIELDS: frozenset[str] = frozenset(
    {
        "purpose",
        "inputs",
        "outputs",
        "constraints",
        "invariants",
        "side_effects",
        "forbidden_changes",
        "optimization_targets",
        "risk_level",
    }
)


@dataclass(frozen=True)
class RefinementResult:
    """Outcome of refine_cpc: refined dict, raw response, validator issues."""

    cpc: dict[str, Any]
    changes: dict[str, Any]
    issues: list[ValidationIssue]
    raw_response: str = ""
    error: str = ""


def refine_cpc(
    *, cpc: dict[str, Any], source: str, llm: LLMAdapter
) -> RefinementResult:
    """Ask llm to refine cpc against source. Returns a merged + validated CPC."""
    prompt = build_refinement_prompt(cpc=cpc, source=source)
    try:
        raw = llm.query(prompt)
    except LLMError as exc:
        return RefinementResult(
            cpc=dict(cpc), changes={}, issues=[], error=f"llm error: {exc}"
        )
    parsed = parse_refinement_response(raw)
    refined = merge_refinement(cpc, parsed)
    issues = validate_cpc(refined)
    return RefinementResult(
        cpc=refined, changes=parsed, issues=issues, raw_response=raw
    )


def build_refinement_prompt(*, cpc: dict[str, Any], source: str) -> str:
    """Render the prompt the LLM sees for one refinement call."""
    cpc_json = json.dumps(cpc, indent=2, sort_keys=True)
    return (
        "You are a Code Purpose Contract refiner. Given a draft CPC and the "
        "source it describes, propose more specific or accurate values for the "
        "editable fields where appropriate.\n\n"
        "Editable fields: purpose, inputs, outputs, constraints, invariants, "
        "side_effects, forbidden_changes, optimization_targets, risk_level.\n\n"
        "Locked fields (never refine): module, language, authority, "
        "source_basis, cohort, super_cohort.\n\n"
        "Current CPC:\n"
        f"{cpc_json}\n\n"
        "Source:\n```python\n"
        f"{source}\n"
        "```\n\n"
        "Respond with a single JSON object on the first line and nothing else. "
        "Include only the editable fields you actually want to change. If you "
        "have nothing to refine, respond with {}.\n\n"
        "Rules:\n"
        "- Never use placeholders (TBD, TODO, unknown, undocumented, FIXME, "
        "XXX, placeholder).\n"
        "- inputs / outputs / constraints / invariants / side_effects / "
        "forbidden_changes / optimization_targets must be JSON arrays of "
        "strings if present.\n"
        "- risk_level must be one of low, medium, high, critical if present.\n"
    )


def parse_refinement_response(response: str) -> dict[str, Any]:
    """Extract a refinement dict from the LLM's response."""
    if not isinstance(response, str) or not response.strip():
        return {}
    obj = _first_json_object(response)
    if obj is None:
        return {}
    try:
        payload = json.loads(obj)
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        if key not in _REFINEABLE_FIELDS:
            continue
        if _contains_placeholder(value):
            continue
        cleaned[key] = value
    return cleaned


def merge_refinement(
    cpc: dict[str, Any], refinement: dict[str, Any]
) -> dict[str, Any]:
    """Return a new dict with refinement applied on top of cpc."""
    merged = dict(cpc)
    for key, value in refinement.items():
        if key in _LOCKED_FIELDS:
            continue
        if key not in _REFINEABLE_FIELDS:
            continue
        merged[key] = value
    return merged


def _contains_placeholder(value: Any) -> bool:
    if isinstance(value, str):
        return is_placeholder(value)
    if isinstance(value, list):
        return any(isinstance(item, str) and is_placeholder(item) for item in value)
    return False


_BRACE_RE = re.compile(r"\{")


def _first_json_object(text: str) -> str | None:
    """Walk text looking for the first balanced top-level JSON object."""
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
