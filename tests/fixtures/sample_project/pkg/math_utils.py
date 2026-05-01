"""Small arithmetic helpers."""

from __future__ import annotations


def double(value: int) -> int:
    """Return twice the input."""
    return value * 2


def triple(value: int) -> int:
    return value * 3


async def fetch_async(value: int) -> int:
    """Mimic an async fetch."""
    return value
