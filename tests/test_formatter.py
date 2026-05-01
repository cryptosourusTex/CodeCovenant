"""Unit tests for code_covenant.contracts.formatter."""

from __future__ import annotations

from code_covenant.contracts.formatter import format_cpc_python, format_cpc_typescript
from code_covenant.contracts.parser import parse_first_cpc


def _sample_cpc() -> dict:
    return {
        "module": "demo.round_trip",
        "purpose": "A long purpose description that will almost certainly wrap across multiple lines in the formatter.",
        "inputs": ["a: int", "b: int"],
        "outputs": ["sum: int"],
        "constraints": [
            "must not raise on valid input",
            "must be deterministic",
        ],
        "invariants": ["output equals a + b"],
        "side_effects": ["None"],
        "forbidden_changes": ["do not change the signature"],
        "optimization_targets": [
            "[clarity] keep one-liner",
            "[speed] constant time",
        ],
        "risk_level": "low",
        "authority": "draft",
        "source_basis": "human_authored",
        "language": "python",
        "cohort": "demo",
        "super_cohort": "demo_suite",
    }


def test_format_python_produces_box_borders():
    output = format_cpc_python(_sample_cpc())
    lines = output.splitlines()
    assert lines[0].startswith("# ╔")
    assert lines[-1].startswith("# ╚")
    for line in lines:
        assert line.startswith("# ")
        assert line.endswith("║") or line.endswith("╗") or line.endswith("╝") or line.endswith("╣")


def test_python_output_round_trips_through_parser():
    original = _sample_cpc()
    rendered = format_cpc_python(original)
    parsed = parse_first_cpc(rendered)
    assert parsed is not None
    for key, value in original.items():
        assert parsed.get(key) == value, f"mismatch on {key}: {parsed.get(key)!r} != {value!r}"


def test_typescript_format_wraps_in_jsdoc():
    output = format_cpc_typescript(_sample_cpc())
    lines = output.splitlines()
    assert lines[0] == "/**"
    assert lines[-1] == " */"
    # Every interior line starts with " * "
    for line in lines[1:-1]:
        assert line.startswith(" * ")


def test_typescript_output_round_trips_through_parser():
    original = _sample_cpc()
    original["language"] = "typescript"
    rendered = format_cpc_typescript(original)
    parsed = parse_first_cpc(rendered)
    assert parsed is not None
    assert parsed["module"] == original["module"]
    assert parsed["inputs"] == original["inputs"]
    assert parsed["language"] == "typescript"


def test_formatter_wraps_long_scalar_values():
    cpc = _sample_cpc()
    cpc["purpose"] = " ".join(["wordy"] * 40)
    rendered = format_cpc_python(cpc)
    # The purpose should occupy at least two continuation lines
    purpose_lines = [line for line in rendered.splitlines() if "wordy" in line]
    assert len(purpose_lines) >= 2
