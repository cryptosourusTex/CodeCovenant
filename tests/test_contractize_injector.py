"""Unit tests for code_covenant.contractize.injector and preserve."""

from __future__ import annotations

from pathlib import Path

from code_covenant.contractize.analyzer import analyze_source
from code_covenant.contractize.drafter import (
    draft_cpc_for_section,
    draft_file_cpc,
)
from code_covenant.contractize.injector import (
    inject_cpcs_into_source,
    section_key,
)
from code_covenant.contractize.preserve import ast_equivalent, compile_ok
from code_covenant.contracts.parser import parse_all_cpcs
from code_covenant.contracts.validator import validate_cpc

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "sample_project"


def _read(relative: str) -> str:
    return (FIXTURE_ROOT / relative).read_text()


def _full_plan(relative: str, module_prefix: str):
    source = _read(relative)
    analysis = analyze_source(relative, source)
    file_cpc = draft_file_cpc(
        analysis, module_prefix=module_prefix, super_cohort="demo_super_cohort"
    )
    section_cpcs = {
        section_key(s): draft_cpc_for_section(
            s, module_prefix=module_prefix, super_cohort="demo_super_cohort"
        )
        for s in analysis.sections
    }
    return source, analysis, file_cpc, section_cpcs


def test_injection_preserves_ast_on_simple_file():
    source, analysis, file_cpc, section_cpcs = _full_plan(
        "pkg/math_utils.py", "pkg.math_utils"
    )
    annotated = inject_cpcs_into_source(source, analysis, file_cpc, section_cpcs)
    assert ast_equivalent(source, annotated)


def test_injection_preserves_ast_on_class_and_decorators():
    source, analysis, file_cpc, section_cpcs = _full_plan(
        "pkg/io_utils.py", "pkg.io_utils"
    )
    annotated = inject_cpcs_into_source(source, analysis, file_cpc, section_cpcs)
    assert ast_equivalent(source, annotated)


def test_annotated_source_compiles():
    source, analysis, file_cpc, section_cpcs = _full_plan(
        "pkg/io_utils.py", "pkg.io_utils"
    )
    annotated = inject_cpcs_into_source(source, analysis, file_cpc, section_cpcs)
    ok, err = compile_ok(annotated)
    assert ok, err


def test_every_injected_cpc_is_parseable_and_valid():
    source, analysis, file_cpc, section_cpcs = _full_plan(
        "pkg/math_utils.py", "pkg.math_utils"
    )
    annotated = inject_cpcs_into_source(source, analysis, file_cpc, section_cpcs)
    parsed_blocks = parse_all_cpcs(annotated)
    assert parsed_blocks, "expected at least one CPC block in annotated output"
    for _s, _e, cpc in parsed_blocks:
        issues = validate_cpc(cpc)
        assert issues == [], f"invalid CPC: {cpc['module']!r} issues={issues}"


def test_injection_indents_method_cpcs_correctly():
    source, analysis, _file_cpc, section_cpcs = _full_plan(
        "pkg/io_utils.py", "pkg.io_utils"
    )
    annotated = inject_cpcs_into_source(source, analysis, None, section_cpcs)
    expected_indent = "    # \u2554"
    assert expected_indent in annotated


def test_decorator_stays_above_its_function_after_injection():
    source, analysis, _file_cpc, section_cpcs = _full_plan(
        "pkg/io_utils.py", "pkg.io_utils"
    )
    annotated = inject_cpcs_into_source(source, analysis, None, section_cpcs)
    assert "@decorated_example\ndef wrapped_callable" in annotated


def test_existing_cpc_prevents_duplication():
    original = '''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ module:       demo                                           ║
# ╚══════════════════════════════════════════════════════════════╝
"""
def foo():
    return 1
'''
    analysis = analyze_source("demo.py", original)
    annotated = inject_cpcs_into_source(original, analysis, None, {})
    assert annotated.count("\u2554") == original.count("\u2554")


def test_ast_not_equivalent_when_source_truly_differs():
    original = "def foo():\n    return 1\n"
    changed = "def foo():\n    return 2\n"
    assert not ast_equivalent(original, changed)


def test_compile_ok_reports_syntax_errors():
    ok, err = compile_ok("def broken(:\n    pass\n")
    assert not ok
    assert "SyntaxError" in err
