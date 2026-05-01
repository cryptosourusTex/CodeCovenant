"""Unit tests for code_covenant.gate.diff."""

from __future__ import annotations

from code_covenant.gate.diff import diff_summary, unified_diff


def test_unified_diff_contains_standard_headers():
    before = "line1\nline2\n"
    after = "line1\nline2-modified\n"
    diff = unified_diff(before, after)
    assert "--- before" in diff
    assert "+++ after" in diff
    assert "-line2" in diff
    assert "+line2-modified" in diff


def test_unified_diff_empty_when_identical():
    text = "a\nb\nc\n"
    assert unified_diff(text, text) == ""


def test_diff_summary_counts_additions_and_removals():
    before = "a\nb\nc\n"
    after = "a\nB\nc\nd\n"
    summary = diff_summary(before, after)
    assert summary["lines_added"] == 2  # B plus d
    assert summary["lines_removed"] == 1  # b
    assert summary["identical"] is False
    assert summary["before_line_count"] == 3
    assert summary["after_line_count"] == 4


def test_diff_summary_identical_flag():
    text = "same\n"
    summary = diff_summary(text, text)
    assert summary["identical"] is True
    assert summary["lines_added"] == 0
    assert summary["lines_removed"] == 0


def test_diff_summary_tolerates_empty_input():
    assert diff_summary("", "")["identical"] is True
    assert diff_summary("", "x\n")["lines_added"] == 1
