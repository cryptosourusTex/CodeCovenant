"""Writes to filesystem; expected hook level 5."""

from __future__ import annotations

from pathlib import Path


def save_text(path: str, content: str) -> None:
    Path(path).write_text(content)
