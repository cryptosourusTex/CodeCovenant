"""Tests for Piranha's deterministic utility mutation engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from code_covenant.piranha.utility_engine import (
    BRANCH_TO_BOOL,
    GUARD_RETURN_TO_CONDITIONAL,
    LIST_ACCUMULATOR_TO_COMPREHENSION,
    LOOP_TO_ANY,
    MutationCandidate,
    UtilityMutationEngine,
)
from code_covenant.portfolio.engines import EngineContext

_HEADER = '''"""Governed fixture.
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╚══════════════════════════════════════════════════════════════╝
"""

'''


def _context(tmp_path: Path, source: str) -> EngineContext:
    return EngineContext(
        target_path=tmp_path / "target.py",
        before_source=source,
        cpc={"module": "demo.target"},
        program="preserve behavior",
        workdir=tmp_path / "work",
    )


def _function(source: str, name: str) -> Any:
    namespace: dict[str, Any] = {}
    exec(compile(source, "<mutation-test>", "exec"), namespace)  # noqa: S102
    return namespace[name]


def test_branch_to_bool_is_typed_stable_and_preserves_header(tmp_path: Path):
    source = (
        _HEADER
        + """def is_ready(value: object) -> bool:
    if value:
        return True
    else:
        return False
"""
    )
    engine = UtilityMutationEngine()
    ctx = _context(tmp_path, source)

    candidates = engine.candidates(ctx)
    result = engine.propose(ctx)
    repeated = engine.propose(ctx)

    assert len(candidates) == 1
    assert isinstance(candidates[0], MutationCandidate)
    assert result.ok, result.error
    assert result.after_source is not None
    assert result.after_source.startswith(_HEADER)
    assert "return bool(value)" in result.after_source
    assert result.extra["strategy"] == BRANCH_TO_BOOL
    assert result.extra["candidate_hash"] == repeated.extra["candidate_hash"]
    assert len(result.extra["candidate_hash"]) == 64
    assert "cpc-byte-preserving" in result.extra["novelty_tags"]
    mutated = _function(result.after_source, "is_ready")
    assert mutated([1]) is True
    assert mutated([]) is False


def test_adjacent_boolean_fallback_becomes_one_return(tmp_path: Path):
    source = (
        _HEADER
        + """def is_blocked(value: object) -> bool:
    if value:
        return False
    return True
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert result.ok, result.error
    assert result.after_source is not None
    assert "return not (value)" in result.after_source
    assert "guard-clause-collapse" in result.extra["novelty_tags"]
    original = _function(source, "is_blocked")
    mutated = _function(result.after_source, "is_blocked")
    for value in (None, [], [1], 0, 1):
        assert mutated(value) == original(value)


def test_adjacent_boolean_fallback_refuses_intervening_comment(tmp_path: Path):
    source = (
        _HEADER
        + """def is_ready(value: object) -> bool:
    if value:
        return True
    # This rationale must remain attached to the fallback.
    return False
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert not result.ok
    assert result.after_source is None


def test_guard_return_becomes_lazy_conditional(tmp_path: Path):
    source = (
        _HEADER
        + """def level(verbose: bool) -> int:
    if verbose:
        return 10
    return 20
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert result.ok, result.error
    assert result.after_source is not None
    assert result.extra["strategy"] == GUARD_RETURN_TO_CONDITIONAL
    assert "return 10 if verbose else 20" in result.after_source
    assert "lazy-arm-preserving" in result.extra["novelty_tags"]
    original = _function(source, "level")
    mutated = _function(result.after_source, "level")
    assert mutated(True) == original(True)
    assert mutated(False) == original(False)


def test_guard_return_refuses_overlong_replacement(tmp_path: Path):
    long_name = "a_very_long_fallback_name_that_would_make_the_replacement_exceed_the_line_limit"
    source = (
        _HEADER
        + f"""def choose(value: bool, {long_name}: object) -> object:
    if value:
        return {long_name}
    return {long_name}
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert not result.ok
    assert result.after_source is None


def test_guard_return_keeps_unselected_arm_lazy(tmp_path: Path):
    source = (
        _HEADER
        + """calls: list[str] = []

def mark(label: str) -> str:
    calls.append(label)
    return label

def choose(primary: bool) -> str:
    if primary:
        return mark("primary")
    return mark("fallback")
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert result.ok, result.error
    assert result.after_source is not None
    mutated = _function(result.after_source, "choose")
    assert mutated(True) == "primary"
    assert mutated.__globals__["calls"] == ["primary"]


def test_loop_to_any_preserves_short_circuit_behavior(tmp_path: Path):
    source = (
        _HEADER
        + """def contains_even(values: list[int]) -> bool:
    for value in values:
        if value % 2 == 0:
            return True
    return False
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert result.ok, result.error
    assert result.after_source is not None
    assert result.extra["strategy"] == LOOP_TO_ANY
    assert "return any(value % 2 == 0 for value in values)" in result.after_source
    original = _function(source, "contains_even")
    mutated = _function(result.after_source, "contains_even")
    for values in ([], [1, 3], [1, 4, 7]):
        assert mutated(values) == original(values)


def test_loop_to_any_refuses_target_observed_by_finally(tmp_path: Path):
    source = (
        _HEADER
        + """observed: list[int] = []

def contains(values: list[int]) -> bool:
    try:
        for value in values:
            if value:
                return True
        return False
    finally:
        observed.append(value)
"""
    )

    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert not result.ok
    assert result.after_source is None


def test_list_accumulator_becomes_filtered_comprehension(tmp_path: Path):
    source = (
        _HEADER
        + """def even_squares(values: list[int]) -> list[int]:
    result = []
    for value in values:
        if value % 2 == 0:
            result.append(value * value)
    return result
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert result.ok, result.error
    assert result.after_source is not None
    assert result.extra["strategy"] == LIST_ACCUMULATOR_TO_COMPREHENSION
    assert "return [value * value for value in values if value % 2 == 0]" in (result.after_source)
    assert "filter-fusion" in result.extra["novelty_tags"]
    original = _function(source, "even_squares")
    mutated = _function(result.after_source, "even_squares")
    assert mutated([-2, -1, 0, 3, 4]) == original([-2, -1, 0, 3, 4])


def test_plain_list_accumulator_becomes_comprehension(tmp_path: Path):
    source = (
        _HEADER
        + """def squares(values: list[int]) -> list[int]:
    result = []
    for value in values:
        result.append(value * value)
    return result
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert result.ok, result.error
    assert result.after_source is not None
    assert result.extra["strategy"] == LIST_ACCUMULATOR_TO_COMPREHENSION
    assert "return [value * value for value in values]" in result.after_source


def test_list_comprehension_refuses_captured_accumulator(tmp_path: Path):
    source = (
        _HEADER
        + """def collect(values: list[int]) -> list[object]:
    def capture() -> list[object]:
        return result

    result = []
    for value in values:
        result.append(capture())
    return result
"""
    )

    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert not result.ok
    assert result.after_source is None


def test_feedback_skips_seen_hash_and_selects_next_candidate(tmp_path: Path):
    source = (
        _HEADER
        + """def is_ready(value: object) -> bool:
    if value:
        return True
    else:
        return False

def contains_even(values: list[int]) -> bool:
    for value in values:
        if value % 2 == 0:
            return True
    return False
"""
    )
    engine = UtilityMutationEngine()
    ctx = _context(tmp_path, source)
    first = engine.propose(ctx)
    assert first.ok
    setattr(
        ctx,
        "feedback",
        (
            {
                "decision": "reject",
                "mutation": {"candidate_hash": first.extra["candidate_hash"]},
            },
        ),
    )

    second = engine.propose(ctx)

    assert second.ok, second.error
    assert first.extra["strategy"] == BRANCH_TO_BOOL
    assert second.extra["strategy"] == LOOP_TO_ANY
    assert second.extra["candidate_hash"] != first.extra["candidate_hash"]


def test_comment_in_patch_range_is_preserved_by_refusing_candidate(tmp_path: Path):
    source = (
        _HEADER
        + """def squares(values: list[int]) -> list[int]:
    result = []
    for value in values:
        # This rationale must survive mutation discovery.
        result.append(value * value)
    return result
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert not result.ok
    assert result.after_source is None
    assert "no unseen" in result.error


def test_loop_to_any_refuses_shadowed_builtin(tmp_path: Path):
    source = (
        _HEADER
        + """def contains(values: list[int], any: object) -> bool:
    for value in values:
        if value:
            return True
    return False
"""
    )
    result = UtilityMutationEngine().propose(_context(tmp_path, source))

    assert not result.ok
    assert result.after_source is None


def test_invalid_source_is_a_failed_result_not_an_exception(tmp_path: Path):
    result = UtilityMutationEngine().propose(_context(tmp_path, "def broken(:\n    pass\n"))

    assert not result.ok
    assert result.after_source is None
    assert "not valid Python" in result.error
