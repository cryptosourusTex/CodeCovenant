"""Unit tests for code_covenant.contracts.parser."""

from __future__ import annotations

from code_covenant.contracts.parser import (
    find_cpc_blocks,
    parse_all_cpcs,
    parse_cpc_block,
    parse_first_cpc,
)

_MINIMAL_CPC = """
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       demo.mod                                       ║
# ║ purpose:      Demo module used to exercise the parser.       ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - must not raise                                           ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - output deterministic                                     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - do not rename fields                                     ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep it simple                                 ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""


def test_find_cpc_blocks_locates_single_block():
    blocks = find_cpc_blocks(_MINIMAL_CPC)
    assert len(blocks) == 1
    start, end = blocks[0]
    assert start < end
    assert start >= 1


def test_find_cpc_blocks_empty_when_no_box():
    assert find_cpc_blocks("def foo(): pass\n") == []


def test_parse_first_cpc_extracts_scalar_and_list_fields():
    cpc = parse_first_cpc(_MINIMAL_CPC)
    assert cpc is not None
    assert cpc["module"] == "demo.mod"
    assert cpc["purpose"].startswith("Demo module used")
    assert cpc["authority"] == "draft"
    assert cpc["inputs"] == ["value: int"]
    assert cpc["outputs"] == ["result: int"]
    assert cpc["optimization_targets"] == ["[clarity] keep it simple"]


def test_parser_joins_wrapped_purpose_continuations():
    source = """
# ╔══════════════════════════════════════════════════════════════╗
# ║ module:       wrap.demo                                      ║
# ║ purpose:      First half of the purpose description and      ║
# ║               second half continues on the next line.        ║
# ║                                                              ║
# ║ authority:    draft                                          ║
# ╚══════════════════════════════════════════════════════════════╝
"""
    cpc = parse_first_cpc(source)
    assert cpc is not None
    assert "First half" in cpc["purpose"]
    assert "second half continues" in cpc["purpose"]


def test_parser_handles_multiple_list_items():
    source = """
# ╔══════════════════════════════════════════════════════════════╗
# ║ constraints:                                                 ║
# ║   - first constraint                                         ║
# ║   - second constraint                                        ║
# ║   - third constraint                                         ║
# ╚══════════════════════════════════════════════════════════════╝
"""
    cpc = parse_first_cpc(source)
    assert cpc is not None
    assert cpc["constraints"] == [
        "first constraint",
        "second constraint",
        "third constraint",
    ]


def test_parser_handles_typescript_jsdoc_prefix():
    source = """
/**
 * ╔══════════════════════════════════════════════════════════════╗
 * ║ module:       ui.demo                                        ║
 * ║ purpose:      TypeScript-formatted CPC.                      ║
 * ║ authority:    draft                                          ║
 * ║ language:     typescript                                     ║
 * ╚══════════════════════════════════════════════════════════════╝
 */
"""
    cpc = parse_first_cpc(source)
    assert cpc is not None
    assert cpc["module"] == "ui.demo"
    assert cpc["language"] == "typescript"


def test_parser_handles_indented_function_level_cpc():
    source = '''
def some_method(x):
    """
    ╔══════════════════════════════════════════════════════════════╗
    ║ module:       pkg.mod.some_method                            ║
    ║ purpose:      Demo function.                                 ║
    ║ authority:    draft                                          ║
    ╚══════════════════════════════════════════════════════════════╝
    """
    return x
'''
    cpc = parse_first_cpc(source)
    assert cpc is not None
    assert cpc["module"] == "pkg.mod.some_method"


def test_parse_all_cpcs_finds_multiple_blocks():
    source = _MINIMAL_CPC + "\n\n" + _MINIMAL_CPC.replace("demo.mod", "demo.other")
    results = parse_all_cpcs(source)
    assert len(results) == 2
    modules = [cpc["module"] for _s, _e, cpc in results]
    assert modules == ["demo.mod", "demo.other"]


def test_parser_tolerates_missing_fields():
    source = """
# ╔══════════════════════════════════════════════════════════════╗
# ║ module:       partial.demo                                   ║
# ╚══════════════════════════════════════════════════════════════╝
"""
    cpc = parse_first_cpc(source)
    assert cpc == {"module": "partial.demo"}


def test_parse_cpc_block_direct_invocation():
    lines = _MINIMAL_CPC.splitlines()
    result = parse_cpc_block(lines)
    assert result["module"] == "demo.mod"
    assert result["language"] == "python"
