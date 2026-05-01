"""Unit tests for code_covenant.contracts.model."""

from __future__ import annotations

import pytest

from code_covenant.contracts.model import (
    AUTHORITY_LEVELS,
    LIST_FIELDS,
    PLACEHOLDER_VALUES,
    REQUIRED_FIELDS,
    RISK_LEVELS,
    SCALAR_FIELDS,
    SOURCE_BASES,
    Cpc,
    is_placeholder,
)


def _valid_cpc_dict() -> dict:
    return {
        "module": "code_covenant.contracts.model",
        "purpose": "Defines schema constants.",
        "inputs": ["value: int"],
        "outputs": ["result: int"],
        "constraints": ["must not raise"],
        "invariants": ["output is deterministic"],
        "side_effects": ["None"],
        "forbidden_changes": ["do not rename fields"],
        "optimization_targets": ["[clarity] keep it small"],
        "risk_level": "critical",
        "authority": "draft",
        "source_basis": "human_authored",
        "language": "python",
        "cohort": "contracts",
        "super_cohort": "code_covenant_core",
    }


def test_schema_constants_are_consistent():
    assert set(REQUIRED_FIELDS) == LIST_FIELDS | SCALAR_FIELDS
    assert AUTHORITY_LEVELS and RISK_LEVELS and SOURCE_BASES
    assert "draft" in AUTHORITY_LEVELS
    assert "critical" in RISK_LEVELS
    assert "implementation_draft" in SOURCE_BASES


def test_required_fields_preserve_order():
    assert REQUIRED_FIELDS[0] == "module"
    assert REQUIRED_FIELDS[1] == "purpose"
    assert REQUIRED_FIELDS[-1] == "super_cohort"


def test_cpc_from_dict_accepts_valid_input():
    cpc = Cpc.from_dict(_valid_cpc_dict())
    assert cpc.module == "code_covenant.contracts.model"
    assert cpc.risk_level == "critical"
    assert cpc.inputs == ("value: int",)


def test_cpc_from_dict_raises_on_missing_field():
    data = _valid_cpc_dict()
    del data["risk_level"]
    with pytest.raises(KeyError):
        Cpc.from_dict(data)


def test_cpc_to_dict_round_trips():
    data = _valid_cpc_dict()
    cpc = Cpc.from_dict(data)
    rendered = cpc.to_dict()
    assert rendered["module"] == data["module"]
    assert rendered["inputs"] == data["inputs"]
    assert rendered["optimization_targets"] == data["optimization_targets"]


def test_placeholder_detection_catches_common_tokens():
    for token in PLACEHOLDER_VALUES:
        assert is_placeholder(token)
        assert is_placeholder(token.lower())
        assert is_placeholder(f"[clarity] {token}")


def test_placeholder_detection_accepts_normal_text():
    assert not is_placeholder("Defines the canonical schema.")
    assert not is_placeholder("result: int")
    assert not is_placeholder("[speed] lower latency")


def test_placeholder_detection_ignores_empty_string():
    assert not is_placeholder("")
    assert not is_placeholder("   ")
    assert not is_placeholder("[clarity]")
