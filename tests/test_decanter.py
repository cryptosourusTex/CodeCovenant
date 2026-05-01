"""Tests for the DECANTER subpackage + CLI."""

from __future__ import annotations

import json
from pathlib import Path

from code_covenant.decanter.artifacts import (
    build_agent_native_payload,
    format_decanter_report,
)
from code_covenant.decanter.levels import (
    EXTERNAL_OR_DESTRUCTIVE_LEVEL,
    HOOK_LEVEL_NAMES,
    LOCAL_READ_LEVEL,
    LOCAL_WRITE_LEVEL,
    OBSERVABLE_LEVEL,
    PASSIVE_HOOK_SAFE_LEVELS,
    PROHIBITED_LEVEL,
    PURE_LEVEL,
)
from code_covenant.decanter.pipeline import DecanterConfig, run_decanter
from code_covenant.decanter.proposer import propose_passive_hook
from code_covenant.decanter.scanner import HookCandidate, scan_source
from code_covenant.decanter.zones import detect_zone_signals
from code_covenant.tools.decanter import main as cli_main

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures" / "decanter_project"


def _candidates_by_section(candidates: list[HookCandidate]) -> dict[str, HookCandidate]:
    return {c.section_name: c for c in candidates}


def test_levels_cover_zero_to_six():
    assert set(HOOK_LEVEL_NAMES) == {0, 1, 2, 3, 4, 5, 6}
    assert PASSIVE_HOOK_SAFE_LEVELS.issubset(set(HOOK_LEVEL_NAMES))
    assert PROHIBITED_LEVEL == 0


def test_detect_zone_signals_flags_prohibited_name():
    signals = detect_zone_signals(name="authenticate_user", source_text="pass")
    assert signals.prohibited
    assert any("name segment" in r for r in signals.prohibited_reasons)


def test_detect_zone_signals_flags_prohibited_import():
    signals = detect_zone_signals(
        name="do_thing",
        source_text="pass",
        file_imports=["import secrets"],
    )
    assert signals.prohibited


def test_detect_zone_signals_flags_destructive_call():
    source = "def go():\n    Path('x').unlink()\n"
    signals = detect_zone_signals(name="go", source_text=source)
    assert signals.destructive
    assert any("unlink" in r for r in signals.destructive_reasons)


def test_detect_zone_signals_flags_write_method_call():
    source = "def save(p, c):\n    Path(p).write_text(c)\n"
    signals = detect_zone_signals(name="save", source_text=source)
    assert signals.writes
    assert any("write_text" in r for r in signals.write_reasons)


def test_detect_zone_signals_flags_sql_destructive_patterns():
    signals = detect_zone_signals(
        name="wipe_users",
        source_text='def wipe_users():\n    q = "DROP TABLE users"\n',
    )
    assert signals.destructive


# ---- false-positive regression tests (real codebases surfaced these) ----


def test_signature_function_is_not_prohibited():
    """`sign` substring must not flag `signature` (jinja/pydantic/inspect)."""
    for name in (
        "_signature_no_eval",
        "adjust_decorator_signatures",
        "_generate_signature_parameters",
        "generate_pydantic_signature",
        "InspectSignature",
    ):
        signals = detect_zone_signals(name=name, source_text="pass")
        assert not signals.prohibited, f"false positive on {name!r}"


def test_token_in_lexer_names_is_not_prohibited():
    """`token` substring must not flag jinja2's lexer Token classes."""
    for name in ("Token", "Tokenizer", "tokenize", "TOKEN_NAME"):
        signals = detect_zone_signals(name=name, source_text="pass")
        assert not signals.prohibited, f"false positive on {name!r}"


def test_author_word_is_not_prohibited():
    """`auth` substring must not flag `author` / `authority`."""
    for name in ("AuthorBio", "get_authority", "authored_at"):
        signals = detect_zone_signals(name=name, source_text="pass")
        assert not signals.prohibited, f"false positive on {name!r}"


def test_composite_pair_still_flagged():
    """`api_key`, `auth_token`, `verify_signature` etc. must still flag."""
    for name in ("api_key", "rotate_api_key", "auth_token", "verify_signature"):
        signals = detect_zone_signals(name=name, source_text="pass")
        assert signals.prohibited, f"missed prohibited composite: {name!r}"


def test_list_remove_is_not_destructive():
    """`my_list.remove(x)` must not be flagged as destructive."""
    source = (
        "def trim(items, junk):\n"
        "    items.remove(junk)\n"
        "    return items\n"
    )
    signals = detect_zone_signals(name="trim", source_text=source)
    assert not signals.destructive


def test_filesystem_remove_is_destructive():
    """`os.remove(path)` and `shutil.rmtree(path)` must still be flagged."""
    src_os = "import os\ndef wipe(p):\n    os.remove(p)\n"
    src_shutil = "import shutil\ndef wipe(p):\n    shutil.rmtree(p)\n"
    assert detect_zone_signals(name="wipe", source_text=src_os).destructive
    assert detect_zone_signals(name="wipe", source_text=src_shutil).destructive


def test_pathlib_unlink_is_destructive():
    src = "from pathlib import Path\ndef wipe(p):\n    Path(p).unlink()\n"
    assert detect_zone_signals(name="wipe", source_text=src).destructive


def test_truncate_string_helper_is_not_destructive():
    """A function literally named `truncate` (string-truncation helper) must not flag."""
    source = (
        "def truncate(value, *, max_len=80):\n"
        "    \"\"\"`truncate` is no-longer used and is deprecated.\"\"\"\n"
        "    return value[:max_len]\n"
    )
    signals = detect_zone_signals(name="truncate", source_text=source)
    assert not signals.destructive


def test_truncate_in_docstring_only_is_not_destructive():
    """Docstring mention of TRUNCATE / truncate must not flag (no SQL string literal)."""
    source = (
        "def helper():\n"
        "    \"\"\"This text mentions TRUNCATE and DROP without being SQL.\"\"\"\n"
        "    return 42\n"
    )
    signals = detect_zone_signals(name="helper", source_text=source)
    assert not signals.destructive


def test_truncate_table_in_string_literal_is_destructive():
    """`TRUNCATE TABLE` inside a string literal still flags as destructive SQL."""
    source = "def go():\n    q = \"TRUNCATE TABLE accounts\"\n    return q\n"
    signals = detect_zone_signals(name="go", source_text=source)
    assert signals.destructive


def test_detect_zone_signals_cpc_critical_risk_is_prohibited():
    signals = detect_zone_signals(
        name="calc",
        source_text="pass",
        cpc={"risk_level": "critical"},
    )
    assert signals.prohibited


def test_scanner_classifies_pure_function():
    candidates = scan_source(FIXTURE_ROOT)
    by_name = _candidates_by_section(candidates)
    assert by_name["double"].hook_level == PURE_LEVEL
    assert by_name["double"].passive_hook_safe


def test_scanner_classifies_observable_function():
    candidates = scan_source(FIXTURE_ROOT)
    by_name = _candidates_by_section(candidates)
    assert by_name["log_and_return"].hook_level == OBSERVABLE_LEVEL


def test_scanner_classifies_local_read():
    candidates = scan_source(FIXTURE_ROOT)
    by_name = _candidates_by_section(candidates)
    assert by_name["read_file"].hook_level == LOCAL_READ_LEVEL


def test_scanner_classifies_local_write():
    candidates = scan_source(FIXTURE_ROOT)
    by_name = _candidates_by_section(candidates)
    assert by_name["save_text"].hook_level == LOCAL_WRITE_LEVEL
    assert by_name["save_text"].writes


def test_scanner_classifies_destructive_as_level_six():
    candidates = scan_source(FIXTURE_ROOT)
    by_name = _candidates_by_section(candidates)
    assert by_name["remove_file"].hook_level == EXTERNAL_OR_DESTRUCTIVE_LEVEL
    assert by_name["remove_file"].destructive


def test_scanner_classifies_prohibited_zone():
    candidates = scan_source(FIXTURE_ROOT)
    by_name = _candidates_by_section(candidates)
    assert by_name["make_token"].hook_level == PROHIBITED_LEVEL
    assert by_name["make_token"].prohibited
    assert by_name["check_password"].hook_level == PROHIBITED_LEVEL


def test_scanner_marks_pure_functions_as_tool_surface_candidates():
    candidates = scan_source(FIXTURE_ROOT)
    by_name = _candidates_by_section(candidates)
    assert by_name["double"].tool_surface_candidate
    assert not by_name["make_token"].tool_surface_candidate
    # Destructive ops should not be a tool surface candidate.
    assert not by_name["remove_file"].tool_surface_candidate


def test_proposer_emits_snippet_for_pure_function():
    candidates = scan_source(FIXTURE_ROOT)
    pure = _candidates_by_section(candidates)["double"]
    snippet = propose_passive_hook(pure)
    assert snippet is not None
    assert "logging" in snippet
    assert "double" in snippet
    assert "DECANTER passive-observation hook" in snippet


def test_proposer_returns_none_for_prohibited():
    candidates = scan_source(FIXTURE_ROOT)
    forbidden = _candidates_by_section(candidates)["make_token"]
    assert propose_passive_hook(forbidden) is None


def test_proposer_returns_none_for_destructive():
    candidates = scan_source(FIXTURE_ROOT)
    destructive = _candidates_by_section(candidates)["remove_file"]
    assert propose_passive_hook(destructive) is None


def test_proposer_returns_none_for_local_write():
    candidates = scan_source(FIXTURE_ROOT)
    writer = _candidates_by_section(candidates)["save_text"]
    assert propose_passive_hook(writer) is None


def test_agent_native_payload_shape_is_stable():
    candidates = scan_source(FIXTURE_ROOT)
    payload = build_agent_native_payload(candidates, source_label=str(FIXTURE_ROOT))
    for key in (
        "version", "source", "total_candidates", "by_level",
        "level_names", "level_descriptions", "candidates",
        "prohibited_zones", "tool_surface_candidates",
    ):
        assert key in payload
    assert payload["total_candidates"] == len(candidates)
    assert payload["by_level"]["0"] >= 2  # two prohibited functions
    assert any(z["module"].endswith("make_token") for z in payload["prohibited_zones"])


def test_format_decanter_report_includes_every_section():
    candidates = scan_source(FIXTURE_ROOT)
    body = format_decanter_report(candidates, source_label=str(FIXTURE_ROOT))
    assert "# DECANTER Report" in body
    assert "## Hook level summary" in body
    assert "## Prohibited zones" in body
    assert "## Destructive sections" in body
    assert "## Tool-surface candidates" in body
    assert "## Passive-hook-ready sections" in body


def test_run_decanter_emits_both_artifacts(tmp_path: Path):
    config = DecanterConfig(
        source_root=FIXTURE_ROOT,
        output_dir=tmp_path / "out",
    )
    result = run_decanter(config)
    assert result.agent_native_map_path is not None
    assert result.agent_native_map_path.exists()
    assert result.report_path is not None
    assert result.report_path.exists()
    payload = json.loads(result.agent_native_map_path.read_text())
    assert payload["total_candidates"] == len(result.candidates)


def test_run_decanter_includes_hook_proposals_for_safe_levels(tmp_path: Path):
    config = DecanterConfig(
        source_root=FIXTURE_ROOT,
        output_dir=tmp_path / "out",
    )
    result = run_decanter(config)
    assert result.hook_proposals
    # No prohibited candidates should appear in proposals.
    for module in result.hook_proposals:
        assert "make_token" not in module
        assert "check_password" not in module
        assert "remove_file" not in module
        assert "save_text" not in module


def test_decanter_cli_returns_zero_on_success(tmp_path: Path, capsys):
    exit_code = cli_main([str(FIXTURE_ROOT), "--output", str(tmp_path / "out")])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "candidates:" in captured.out
    assert "agent_native_map" in captured.out


def test_decanter_cli_rejects_missing_source(tmp_path: Path, capsys):
    exit_code = cli_main([str(tmp_path / "does_not_exist")])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert "not found" in captured.err
