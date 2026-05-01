"""Destructive filesystem ops; expected hook level 6."""

from __future__ import annotations

from pathlib import Path


def remove_file(path: str) -> None:
    Path(path).unlink()
