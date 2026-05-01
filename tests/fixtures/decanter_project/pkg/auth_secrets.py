"""Sensitive auth/secret handling; expected hook level 0 (prohibited)."""

from __future__ import annotations

import secrets


def make_token() -> str:
    return secrets.token_hex(16)


def check_password(candidate: str, expected: str) -> bool:
    return candidate == expected
