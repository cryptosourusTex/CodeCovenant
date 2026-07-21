"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.scope                  ║
# ║ purpose:      Filter a list of TargetRecords down to the     ║
# ║               subset a run is interested in: by cohort,      ║
# ║               super_cohort, module glob, authority, or       ║
# ║               minimum/maximum risk level.                    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - targets: list[TargetRecord]                              ║
# ║   - scope: ScopeFilter                                       ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list[TargetRecord] matching every active scope rule      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Empty filter must return every target                    ║
# ║   - Must never mutate the input records                      ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output is a subset of input, preserving order            ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not weaken the authority/risk ordering                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one obvious filter pass                        ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field

from code_covenant.portfolio.inventory import TargetRecord

_RISK_ORDER: dict[str, int] = {"low": 0, "medium": 1, "high": 2, "critical": 3}


@dataclass
class ScopeFilter:
    """Declarative selection rules for a portfolio run."""

    modules: list[str] = field(default_factory=list)
    cohorts: list[str] = field(default_factory=list)
    super_cohorts: list[str] = field(default_factory=list)
    authorities: list[str] = field(default_factory=list)
    max_risk: str | None = None
    min_risk: str | None = None


def apply_scope(targets: list[TargetRecord], scope: ScopeFilter | None) -> list[TargetRecord]:
    """Return the subset of targets that pass every active scope rule."""
    if scope is None:
        return list(targets)
    result: list[TargetRecord] = []
    for target in targets:
        if not _module_matches(target, scope.modules):
            continue
        if scope.cohorts and _cpc_field(target, "cohort") not in scope.cohorts:
            continue
        if scope.super_cohorts and _cpc_field(target, "super_cohort") not in scope.super_cohorts:
            continue
        if scope.authorities and _cpc_field(target, "authority") not in scope.authorities:
            continue
        if not _risk_within(target, scope.min_risk, scope.max_risk):
            continue
        result.append(target)
    return result


def _cpc_field(target: TargetRecord, field_name: str) -> str:
    value = target.cpc.get(field_name, "")
    return str(value).strip() if isinstance(value, str) else ""


def _module_matches(target: TargetRecord, patterns: list[str]) -> bool:
    if not patterns:
        return True
    return any(fnmatch.fnmatchcase(target.module, pattern) for pattern in patterns)


def _risk_within(target: TargetRecord, min_risk: str | None, max_risk: str | None) -> bool:
    risk = _cpc_field(target, "risk_level")
    # Unknown or missing risk is not evidence of low risk. Fail closed at the
    # top of the ordering so bounded mutation scopes exclude it.
    rank = _RISK_ORDER.get(risk, _RISK_ORDER["critical"])
    if min_risk and rank < _RISK_ORDER.get(min_risk, 0):
        return False
    if max_risk and rank > _RISK_ORDER.get(max_risk, 3):
        return False
    return True
