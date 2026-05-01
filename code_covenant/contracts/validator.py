"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contracts.validator              ║
# ║ purpose:      Validate a parsed CPC dict against the schema: ║
# ║               required fields populated, enum values in the  ║
# ║               allowed sets, no placeholder strings, module   ║
# ║               path consistent with the file location.        ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - cpc: dict parsed by code_covenant.contracts.parser       ║
# ║   - module_prefix: str | None (file-derived module prefix)   ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - List of ValidationIssue records (empty means valid)      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on any dict shape                         ║
# ║   - Must report every issue, not just the first              ║
# ║   - Must remain deterministic for identical inputs           ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Empty issue list iff the CPC is schema-valid             ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not weaken placeholder detection                      ║
# ║   - Do not silently normalize enum values                    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] exhaustive issue reporting                  ║
# ║   - [clarity] human-readable issue messages                  ║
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

from dataclasses import dataclass
from typing import Any

from code_covenant.contracts.model import (
    AUTHORITY_LEVELS,
    LANGUAGES,
    LIST_FIELDS,
    REQUIRED_FIELDS,
    RISK_LEVELS,
    SCALAR_FIELDS,
    SOURCE_BASES,
    is_placeholder,
)

_ENUM_FIELDS: dict[str, frozenset[str]] = {
    "authority": AUTHORITY_LEVELS,
    "source_basis": SOURCE_BASES,
    "risk_level": RISK_LEVELS,
    "language": LANGUAGES,
}


@dataclass(frozen=True)
class ValidationIssue:
    """A single schema violation against a CPC dict."""

    field: str
    message: str

    def __str__(self) -> str:
        return f"{self.field}: {self.message}"


def validate_cpc(cpc: dict[str, Any], module_prefix: str | None = None) -> list[ValidationIssue]:
    """Return a list of validation issues for a parsed CPC dict."""
    issues: list[ValidationIssue] = []
    issues.extend(_check_required_fields(cpc))
    issues.extend(_check_scalar_emptiness(cpc))
    issues.extend(_check_list_emptiness(cpc))
    issues.extend(_check_enum_fields(cpc))
    issues.extend(_check_placeholders(cpc))
    if module_prefix is not None and cpc.get("module"):
        issues.extend(_check_module_prefix(cpc, module_prefix))
    return issues


def _check_required_fields(cpc: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for name in REQUIRED_FIELDS:
        if name not in cpc:
            issues.append(ValidationIssue(field=name, message="missing required field"))
    return issues


def _check_scalar_emptiness(cpc: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for name in SCALAR_FIELDS:
        if name not in cpc:
            continue
        value = cpc[name]
        if not isinstance(value, str) or not value.strip():
            issues.append(ValidationIssue(field=name, message="scalar field is empty"))
    return issues


def _check_list_emptiness(cpc: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for name in LIST_FIELDS:
        if name not in cpc:
            continue
        value = cpc[name]
        if not isinstance(value, list):
            issues.append(ValidationIssue(field=name, message="list field is not a list"))
            continue
        if not value:
            issues.append(ValidationIssue(field=name, message="list field has no items"))
    return issues


def _check_enum_fields(cpc: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for name, allowed in _ENUM_FIELDS.items():
        if name not in cpc:
            continue
        value = cpc[name]
        if isinstance(value, str) and value.strip() in allowed:
            continue
        issues.append(
            ValidationIssue(
                field=name,
                message=f"value {value!r} is not one of {sorted(allowed)}",
            )
        )
    return issues


def _check_placeholders(cpc: dict[str, Any]) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for name in REQUIRED_FIELDS:
        if name not in cpc:
            continue
        value = cpc[name]
        if isinstance(value, str):
            if is_placeholder(value):
                issues.append(
                    ValidationIssue(field=name, message=f"placeholder value {value!r}")
                )
        elif isinstance(value, list):
            for idx, item in enumerate(value):
                if isinstance(item, str) and is_placeholder(item):
                    issues.append(
                        ValidationIssue(
                            field=name,
                            message=f"placeholder value at index {idx}: {item!r}",
                        )
                    )
    return issues


def _check_module_prefix(cpc: dict[str, Any], module_prefix: str) -> list[ValidationIssue]:
    module = cpc.get("module", "")
    if not isinstance(module, str) or not module.startswith(module_prefix):
        return [
            ValidationIssue(
                field="module",
                message=(
                    f"value {module!r} must start with file-derived prefix "
                    f"{module_prefix!r}"
                ),
            )
        ]
    return []
