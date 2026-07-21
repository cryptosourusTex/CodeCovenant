"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha.policy                   ║
# ║ purpose:      Declare the immutable safety and utility gate  ║
# ║               used by beneficial-mutation campaigns.         ║
# ║ inputs:                                                      ║
# ║   - operator-selected policy fields                          ║
# ║ outputs:                                                     ║
# ║   - UtilityPolicy                                            ║
# ║ constraints:                                                 ║
# ║   - Defaults are fail-closed and require behavior tests      ║
# ║ invariants:                                                   ║
# ║   - Required built-in metrics are always explicitly named    ║
# ║ side_effects:                                                 ║
# ║   - None                                                     ║
# ║ forbidden_changes:                                           ║
# ║   - Do not make security gates model-configurable            ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one serialisable promotion policy              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


BUILTIN_UTILITY_METRICS: frozenset[str] = frozenset(
    {"source_bytes", "ast_nodes", "branch_nodes", "bytecode_instructions"}
)
RISK_ORDER: Mapping[str, int] = MappingProxyType({"low": 0, "medium": 1, "high": 2, "critical": 3})


@dataclass(frozen=True)
class UtilityPolicy:
    """External policy that a mutation engine can neither edit nor bypass."""

    required_metrics: frozenset[str] = field(
        default_factory=lambda: frozenset({"source_bytes", "branch_nodes", "bytecode_instructions"})
    )
    minimize_metrics: frozenset[str] = field(
        default_factory=lambda: frozenset(BUILTIN_UTILITY_METRICS)
    )
    require_tests: bool = True
    require_process_confinement: bool = True
    preserve_cpc_bytes: bool = True
    preserve_public_api: bool = True
    forbid_capability_expansion: bool = True
    max_changed_lines: int = 80
    max_candidate_bytes: int = 2 * 1024 * 1024
    max_size_ratio: float = 1.25
    max_risk: str = "medium"

    def __post_init__(self) -> None:
        unknown = self.required_metrics - BUILTIN_UTILITY_METRICS
        if unknown:
            raise ValueError(f"unknown built-in utility metrics: {sorted(unknown)}")
        unknown_minimize = self.minimize_metrics - BUILTIN_UTILITY_METRICS
        if unknown_minimize:
            raise ValueError(f"unknown minimized utility metrics: {sorted(unknown_minimize)}")
        if not self.required_metrics:
            raise ValueError("utility policy requires at least one metric")
        wrong_direction = self.required_metrics - self.minimize_metrics
        if wrong_direction:
            raise ValueError(f"built-in count metrics must be minimized: {sorted(wrong_direction)}")
        if self.max_changed_lines < 1:
            raise ValueError("max_changed_lines must be positive")
        if self.max_candidate_bytes < 1:
            raise ValueError("max_candidate_bytes must be positive")
        if self.max_size_ratio < 1.0:
            raise ValueError("max_size_ratio must be at least 1.0")
        if self.max_risk not in RISK_ORDER:
            raise ValueError(f"unknown utility max_risk: {self.max_risk!r}")

    def allows_risk(self, risk: str) -> bool:
        """Return whether a CPC risk is within the immutable campaign ceiling."""
        rank = RISK_ORDER.get(risk, RISK_ORDER["critical"])
        return rank <= RISK_ORDER[self.max_risk]
