"""Unit tests for code_covenant.contractize.analyzer."""

from __future__ import annotations

from pathlib import Path

from code_covenant.contractize.analyzer import analyze_source

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "sample_project"


def _read(relative: str) -> str:
    return (FIXTURE_ROOT / relative).read_text()


def test_analyzer_lists_top_level_functions():
    analysis = analyze_source("pkg/math_utils.py", _read("pkg/math_utils.py"))
    assert analysis.parse_error == ""
    names = sorted(s.name for s in analysis.sections)
    assert names == ["double", "fetch_async", "triple"]


def test_analyzer_tags_async_functions():
    analysis = analyze_source("pkg/math_utils.py", _read("pkg/math_utils.py"))
    async_section = next(s for s in analysis.sections if s.name == "fetch_async")
    assert async_section.kind == "async_function"


def test_analyzer_captures_class_and_methods():
    analysis = analyze_source("pkg/io_utils.py", _read("pkg/io_utils.py"))
    kinds = {s.name: s.kind for s in analysis.sections}
    assert kinds["Greeter"] == "class"
    assert kinds["greet"] == "method"
    assert kinds["shout"] == "method"


def test_analyzer_detects_io_flags():
    analysis = analyze_source("pkg/io_utils.py", _read("pkg/io_utils.py"))
    save_text = next(s for s in analysis.sections if s.name == "save_text")
    assert save_text.has_io
    assert save_text.has_filesystem


def test_analyzer_pure_function_has_no_io():
    analysis = analyze_source("pkg/math_utils.py", _read("pkg/math_utils.py"))
    double = next(s for s in analysis.sections if s.name == "double")
    assert not double.has_io
    assert not double.has_network
    assert not double.has_filesystem


def test_analyzer_handles_decorated_function_insert_line():
    analysis = analyze_source("pkg/io_utils.py", _read("pkg/io_utils.py"))
    wrapped = next(s for s in analysis.sections if s.name == "wrapped_callable")
    assert wrapped.insert_line < wrapped.start_line


def test_analyzer_records_parameters_and_returns():
    analysis = analyze_source("pkg/math_utils.py", _read("pkg/math_utils.py"))
    double = next(s for s in analysis.sections if s.name == "double")
    assert double.params == [{"name": "value", "type": "int"}]
    assert double.returns == "int"


def test_analyzer_does_not_raise_on_syntax_error():
    bad = "def broken(:\n    pass\n"
    analysis = analyze_source("broken.py", bad)
    assert analysis.parse_error.startswith("SyntaxError")
    assert analysis.sections == []


def test_analyzer_flags_existing_cpc():
    source = '''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ module: demo                                                 ║
# ╚══════════════════════════════════════════════════════════════╝
"""
def foo():
    return 1
'''
    analysis = analyze_source("demo.py", source)
    assert analysis.file_has_existing_cpc
