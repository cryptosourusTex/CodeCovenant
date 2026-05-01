"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contracts.model                  ║
# ║ purpose:      Define the Code Purpose Contract data model,   ║
# ║               enum sets, required field list, and the        ║
# ║               forbidden placeholder vocabulary. This module  ║
# ║               is the single source of truth for the schema.  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - A dict of parsed CPC fields                              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Cpc dataclass instances                                  ║
# ║   - Schema constants (required fields, enum sets)            ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Changing a required field name is a breaking change      ║
# ║   - Enum value sets must stay aligned with docs/CPC_SCHEMA   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - REQUIRED_FIELDS is a superset of LIST_FIELDS and         ║
# ║     SCALAR_FIELDS union                                      ║
# ║   - Every enum set is non-empty                              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not rename required fields without a migration        ║
# ║   - Do not silently coerce invalid enum values               ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep schema constants auditable at a glance    ║
# ║   - [robustness] reject malformed contracts deterministically║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contracts                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

LIST_FIELDS: frozenset[str] = frozenset(
    {
        "inputs",
        "outputs",
        "constraints",
        "invariants",
        "side_effects",
        "forbidden_changes",
        "optimization_targets",
    }
)

SCALAR_FIELDS: frozenset[str] = frozenset(
    {
        "module",
        "purpose",
        "risk_level",
        "authority",
        "source_basis",
        "language",
        "cohort",
        "super_cohort",
    }
)

REQUIRED_FIELDS: tuple[str, ...] = (
    "module",
    "purpose",
    "inputs",
    "outputs",
    "constraints",
    "invariants",
    "side_effects",
    "forbidden_changes",
    "optimization_targets",
    "risk_level",
    "authority",
    "source_basis",
    "language",
    "cohort",
    "super_cohort",
)

AUTHORITY_LEVELS: frozenset[str] = frozenset({"draft", "reviewed", "locked"})

SOURCE_BASES: frozenset[str] = frozenset(
    {
        "implementation_draft",
        "spec_derived",
        "reverse_engineered",
        "human_authored",
        "agent_authored",
    }
)

RISK_LEVELS: frozenset[str] = frozenset({"low", "medium", "high", "critical"})

LANGUAGES: frozenset[str] = frozenset({"python", "typescript", "javascript"})

PLACEHOLDER_VALUES: frozenset[str] = frozenset(
    {"TBD", "TODO", "UNKNOWN", "UNDOCUMENTED", "FIXME", "XXX", "PLACEHOLDER"}
)


@dataclass(frozen=True)
class Cpc:
    """A parsed, validated Code Purpose Contract."""

    module: str
    purpose: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    constraints: tuple[str, ...]
    invariants: tuple[str, ...]
    side_effects: tuple[str, ...]
    forbidden_changes: tuple[str, ...]
    optimization_targets: tuple[str, ...]
    risk_level: str
    authority: str
    source_basis: str
    language: str
    cohort: str
    super_cohort: str
    source_line: int = 0
    source_end_line: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, source_line: int = 0, source_end_line: int = 0) -> Cpc:
        """Build a Cpc from a parsed dict. Raises KeyError if required fields are missing."""
        missing = [f for f in REQUIRED_FIELDS if f not in data]
        if missing:
            raise KeyError(f"CPC missing required fields: {missing}")
        extra = {k: v for k, v in data.items() if k not in REQUIRED_FIELDS}
        return cls(
            module=str(data["module"]).strip(),
            purpose=str(data["purpose"]).strip(),
            inputs=tuple(data["inputs"]),
            outputs=tuple(data["outputs"]),
            constraints=tuple(data["constraints"]),
            invariants=tuple(data["invariants"]),
            side_effects=tuple(data["side_effects"]),
            forbidden_changes=tuple(data["forbidden_changes"]),
            optimization_targets=tuple(data["optimization_targets"]),
            risk_level=str(data["risk_level"]).strip(),
            authority=str(data["authority"]).strip(),
            source_basis=str(data["source_basis"]).strip(),
            language=str(data["language"]).strip(),
            cohort=str(data["cohort"]).strip(),
            super_cohort=str(data["super_cohort"]).strip(),
            source_line=source_line,
            source_end_line=source_end_line,
            extra=extra,
        )

    def to_dict(self) -> dict[str, Any]:
        """Render back to a plain dict, list fields as lists."""
        return {
            "module": self.module,
            "purpose": self.purpose,
            "inputs": list(self.inputs),
            "outputs": list(self.outputs),
            "constraints": list(self.constraints),
            "invariants": list(self.invariants),
            "side_effects": list(self.side_effects),
            "forbidden_changes": list(self.forbidden_changes),
            "optimization_targets": list(self.optimization_targets),
            "risk_level": self.risk_level,
            "authority": self.authority,
            "source_basis": self.source_basis,
            "language": self.language,
            "cohort": self.cohort,
            "super_cohort": self.super_cohort,
        }


def is_placeholder(text: str) -> bool:
    """Return True if text, ignoring a leading [tag] prefix, is a known placeholder."""
    if not isinstance(text, str):
        return False
    stripped = text.strip()
    if stripped.startswith("[") and "]" in stripped:
        closing = stripped.index("]")
        stripped = stripped[closing + 1 :].strip()
    if not stripped:
        return False
    return stripped.upper() in PLACEHOLDER_VALUES
