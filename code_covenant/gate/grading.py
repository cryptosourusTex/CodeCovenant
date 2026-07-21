"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.grading                     ║
# ║ purpose:      Grade a proposal's constraint preservation,    ║
# ║               compute its risk grade from the CPC, and       ║
# ║               derive a merge/review/reject decision from     ║
# ║               the combined gate, constraint, and risk state. ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - before_cpc, after_cpc: parsed CPC dicts or None          ║
# ║   - gate results (compile, test, benchmark)                  ║
# ║   - merge_mode: "auto" | "review" | "never"                  ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[ConstraintGrade]                                    ║
# ║   - risk grade string                                        ║
# ║   - Decision record with outcome and reason                  ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Any FAIL gate or constraint must yield 'reject'          ║
# ║   - Any PARTIAL constraint or high/critical risk must yield  ║
# ║     at most 'review', never 'merge'                          ║
# ║   - Must tolerate missing CPCs without raising               ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Decision is one of merge, review, reject                 ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not weaken the FAIL-on-missing-constraint rule        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] deterministic grading                       ║
# ║   - [clarity] human-readable reasons                         ║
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

import re
from dataclasses import dataclass
from typing import Any

from code_covenant.gate.gates import GateResult
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from code_covenant.llm import LLMAdapter

_REVIEW_RISK: frozenset[str] = frozenset({"high", "critical"})
_VALID_DECISIONS: frozenset[str] = frozenset({"merge", "review", "reject"})


@dataclass(frozen=True)
class ConstraintGrade:
    """One constraint's preservation grade."""

    text: str
    grade: str
    reason: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"text": self.text, "grade": self.grade, "reason": self.reason}


@dataclass(frozen=True)
class Decision:
    """The merge/review/reject verdict for a proposal."""

    outcome: str
    reason: str

    def __post_init__(self) -> None:
        if self.outcome not in _VALID_DECISIONS:
            raise ValueError(f"invalid decision outcome: {self.outcome!r}")

    def as_dict(self) -> dict[str, str]:
        return {"outcome": self.outcome, "reason": self.reason}


def grade_constraints(
    before_cpc: dict[str, Any] | None,
    after_cpc: dict[str, Any] | None,
) -> list[ConstraintGrade]:
    """Grade each before-constraint against the after-CPC."""
    if before_cpc is None:
        return [ConstraintGrade("<no CPC>", "FAIL", "before CPC missing")]
    if after_cpc is None:
        return [
            ConstraintGrade(c, "FAIL", "after CPC missing")
            for c in before_cpc.get("constraints", [])
        ]
    before_items: list[str] = list(before_cpc.get("constraints", []))
    after_items: list[str] = list(after_cpc.get("constraints", []))
    normalized_after = [_normalise(x) for x in after_items]
    grades: list[ConstraintGrade] = []
    for constraint in before_items:
        grades.append(_grade_one_constraint(constraint, after_items, normalized_after))
    return grades


def grade_risk(cpc: dict[str, Any] | None) -> str:
    """Return the CPC's risk grade, or 'critical' when the CPC is missing."""
    if cpc is None:
        return "critical"
    value = cpc.get("risk_level", "")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return "critical"


def decide(
    compile_result: GateResult,
    test_result: GateResult | None,
    benchmark_result: GateResult | None,
    constraint_grades: list[ConstraintGrade],
    risk: str,
    merge_mode: str = "review",
    after_validator_issues: list[str] | None = None,
) -> Decision:
    """Combine gate + grading signals into a merge/review/reject verdict."""
    if not compile_result.ok:
        return Decision("reject", f"compile gate failed: {compile_result.error}")
    if test_result is not None and not test_result.ok:
        detail = test_result.error or test_result.stderr[-200:] or f"exit {test_result.exit_code}"
        return Decision("reject", f"test gate failed: {detail}")
    if benchmark_result is not None and not benchmark_result.ok:
        detail = benchmark_result.error or f"exit {benchmark_result.exit_code}"
        return Decision("reject", f"benchmark gate failed: {detail}")
    if after_validator_issues:
        return Decision(
            "reject",
            f"after-CPC failed validation: {after_validator_issues[0]}",
        )
    if any(g.grade == "FAIL" for g in constraint_grades):
        dropped = next(g for g in constraint_grades if g.grade == "FAIL")
        return Decision("reject", f"constraint FAIL: {dropped.text!r}")

    partial = [g for g in constraint_grades if g.grade == "PARTIAL"]
    if partial:
        return Decision(
            "review",
            f"{len(partial)} constraint(s) PARTIAL; human review required",
        )
    if risk in _REVIEW_RISK:
        return Decision("review", f"risk_level {risk!r} requires review")
    if merge_mode == "auto":
        return Decision("merge", "all gates PASS; auto-merge enabled")
    if merge_mode == "never":
        return Decision("review", "merge_mode=never; recorded for manual merge")
    return Decision("review", "merge_mode=review; queued for human approval")


def select_grades(
    *,
    before_source: str,
    after_source: str,
    before_cpc: dict[str, Any] | None,
    after_cpc: dict[str, Any] | None,
    semantic_grader: "LLMAdapter | None" = None,
) -> list[ConstraintGrade]:
    """Dispatch to literal or semantic grading based on whether semantic_grader is set."""
    if semantic_grader is None:
        return grade_constraints(before_cpc, after_cpc)
    from code_covenant.gate.semantic import semantic_grade_constraints

    return semantic_grade_constraints(
        before_source=before_source,
        after_source=after_source,
        before_cpc=before_cpc,
        llm=semantic_grader,
    )


def _grade_one_constraint(
    constraint: str,
    after_items: list[str],
    normalized_after: list[str],
) -> ConstraintGrade:
    if constraint in after_items:
        return ConstraintGrade(constraint, "PASS", "exact match preserved")
    norm = _normalise(constraint)
    if norm in normalized_after:
        return ConstraintGrade(
            constraint, "PARTIAL", "equivalent constraint present with minor edits"
        )
    return ConstraintGrade(
        constraint,
        "FAIL",
        "constraint was dropped or substantively rewritten",
    )


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower().rstrip(".")
