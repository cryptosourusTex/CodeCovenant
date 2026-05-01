"""Helpers that touch process I/O and the filesystem."""

from __future__ import annotations

import logging
import os
from pathlib import Path


LOG = logging.getLogger(__name__)


def save_text(path: str, content: str) -> None:
    """Write content to path on disk."""
    Path(path).write_text(content)
    LOG.info("wrote %s", path)


def read_home() -> str:
    home = os.environ.get("HOME", "")
    return home


class Greeter:
    """Simple greeter with a configurable suffix."""

    def __init__(self, suffix: str = "!") -> None:
        self.suffix = suffix

    def greet(self, name: str) -> str:
        """Return a greeting string."""
        return f"Hello, {name}{self.suffix}"

    def shout(self, name: str) -> str:
        return self.greet(name).upper()


def decorated_example(func):
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)

    return wrapper


@decorated_example
def wrapped_callable(value: int) -> int:
    """A decorated function used to test decorator-safe injection."""
    return value + 1
