"""Unit tests for code_covenant.gate.checkpoint and ledger."""

from __future__ import annotations

from pathlib import Path

from code_covenant.gate.checkpoint import restore_checkpoint, save_checkpoint
from code_covenant.gate.ledger import append_ledger_entry, read_ledger


def test_save_checkpoint_copies_bytes_exactly(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_bytes(b"one\ntwo\nthree\n")
    checkpoint = tmp_path / "checkpoints" / "target.py"
    returned = save_checkpoint(target, checkpoint)
    assert returned == checkpoint
    assert checkpoint.read_bytes() == target.read_bytes()


def test_restore_checkpoint_puts_bytes_back(tmp_path: Path):
    target = tmp_path / "target.py"
    target.write_bytes(b"original\n")
    checkpoint = tmp_path / "check.py"
    save_checkpoint(target, checkpoint)
    target.write_bytes(b"replaced\n")
    restore_checkpoint(target, checkpoint)
    assert target.read_bytes() == b"original\n"


def test_append_ledger_entry_creates_parent_dirs(tmp_path: Path):
    ledger_path = tmp_path / "deep" / "nested" / "ledger.jsonl"
    append_ledger_entry(ledger_path, {"a": 1})
    assert ledger_path.exists()


def test_append_ledger_entry_produces_jsonl(tmp_path: Path):
    ledger_path = tmp_path / "ledger.jsonl"
    append_ledger_entry(ledger_path, {"id": 1, "x": "one"})
    append_ledger_entry(ledger_path, {"id": 2, "x": "two"})
    append_ledger_entry(ledger_path, {"id": 3, "x": "three"})
    entries = read_ledger(ledger_path)
    assert [e["id"] for e in entries] == [1, 2, 3]
    assert entries[1]["x"] == "two"


def test_read_ledger_returns_empty_for_missing_file(tmp_path: Path):
    assert read_ledger(tmp_path / "missing.jsonl") == []


def test_ledger_ignores_blank_lines(tmp_path: Path):
    ledger_path = tmp_path / "ledger.jsonl"
    ledger_path.write_text("\n\n{\"x\": 1}\n\n{\"x\": 2}\n")
    assert [e["x"] for e in read_ledger(ledger_path)] == [1, 2]
