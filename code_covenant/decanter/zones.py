"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.decanter.zones                   ║
# ║ purpose:      Static analysis primitives used to classify a  ║
# ║               section's agent-readiness: prohibited-zone     ║
# ║               detection (auth/secrets/crypto), destructive   ║
# ║               call detection, and read/write method          ║
# ║               classification.                                ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Source text, ast nodes, and optional CPC dicts           ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - ZoneSignals dataclass with boolean flags                 ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must avoid substring false positives — match name        ║
# ║     segments, not raw substrings                             ║
# ║   - Destructive .remove() must require a known filesystem    ║
# ║     receiver (not list/set/queue)                            ║
# ║   - SQL patterns must come from string literals only         ║
# ║   - Must not raise on malformed input                        ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - ZoneSignals only exposes booleans and string lists       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not reintroduce raw substring name matching           ║
# ║   - Do not flag list.remove() / set.remove() as destructive  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] precise segment + receiver matching           ║
# ║   - [robustness] string-literal SQL detection                ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       decanter                                       ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Any

# Strong segment matches: any function or class whose name contains one of
# these as a *segment* (split on _ and case boundaries) is prohibited.
_PROHIBITED_SEGMENTS: frozenset[str] = frozenset(
    {
        "password", "passwd", "passphrase", "secret", "credential",
        "credentials", "encrypt", "decrypt", "authenticate", "authorize",
        "login", "logout",
    }
)

# Composite segment pairs: (left, right) — both segments must appear
# adjacent in the name to flag. Catches `auth_token`, `api_key`, etc.
# without flagging bare `auth` (matches `author`) or bare `token`
# (matches jinja2 lexer tokens).
_PROHIBITED_PAIRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("auth", "token"), ("auth", "header"), ("api", "key"),
        ("api", "token"), ("private", "key"), ("public", "key"),
        ("session", "key"), ("session", "token"), ("access", "token"),
        ("refresh", "token"), ("bearer", "token"), ("hash", "password"),
        ("verify", "signature"), ("sign", "request"), ("sign", "data"),
        ("sign", "token"), ("decrypt", "key"), ("encrypt", "key"),
    }
)

_PROHIBITED_IMPORT_ROOTS: frozenset[str] = frozenset(
    {"secrets", "hmac", "jwt", "bcrypt", "cryptography", "paramiko"}
)

# Methods that are unambiguously destructive regardless of receiver.
_DESTRUCTIVE_METHODS: frozenset[str] = frozenset(
    {"unlink", "rmtree", "rmdir", "wipe", "erase"}
)

# Receiver-conditional destructive methods: only fire when the receiver
# root looks like a filesystem / OS module, not when called on a list,
# set, queue, or arbitrary object.
_DESTRUCTIVE_RECEIVERS: frozenset[str] = frozenset(
    {"os", "shutil", "pathlib", "Path"}
)
_DESTRUCTIVE_BY_RECEIVER: frozenset[str] = frozenset(
    {"remove", "removedirs", "delete"}
)

_WRITE_METHODS: frozenset[str] = frozenset(
    {
        "write", "writelines", "write_text", "write_bytes",
        "save", "persist", "insert", "update", "upsert",
        "create", "post", "put", "patch",
    }
)

_READ_METHODS: frozenset[str] = frozenset(
    {
        "read", "readline", "readlines", "read_text", "read_bytes",
        "load", "get", "fetch", "select", "query",
    }
)

# Tightened SQL patterns. Each requires a SQL "qualifier" word so a
# `truncate` function or a docstring containing the word `truncate` no
# longer trips the detector.
_SQL_DESTRUCTIVE_PATTERNS: tuple[str, ...] = (
    "DROP TABLE", "DROP INDEX", "DROP DATABASE",
    "TRUNCATE TABLE", "DELETE FROM",
)

_CAMEL_BOUNDARY_RE = re.compile(r"(?<!^)(?=[A-Z])")


@dataclass
class ZoneSignals:
    """Boolean flags + reasons used to classify a code section."""

    prohibited: bool = False
    destructive: bool = False
    writes: bool = False
    reads: bool = False
    prohibited_reasons: list[str] = field(default_factory=list)
    destructive_reasons: list[str] = field(default_factory=list)
    write_reasons: list[str] = field(default_factory=list)


def detect_zone_signals(
    *,
    name: str = "",
    source_text: str = "",
    file_imports: list[str] | None = None,
    cpc: dict[str, Any] | None = None,
) -> ZoneSignals:
    """Run every static check against a section and return combined signals."""
    signals = ZoneSignals()
    _check_prohibited_name(name, signals)
    _check_cpc_markers(cpc, signals)
    _check_imports(file_imports or [], signals)
    _check_string_literal_sql(source_text, signals)
    _check_ast_calls(source_text, signals)
    signals.prohibited_reasons = _unique(signals.prohibited_reasons)
    signals.destructive_reasons = _unique(signals.destructive_reasons)
    signals.write_reasons = _unique(signals.write_reasons)
    return signals


def _name_segments(name: str) -> list[str]:
    """Split a name on underscores and CamelCase boundaries; lowercased."""
    if not name:
        return []
    spaced = _CAMEL_BOUNDARY_RE.sub(" ", name)
    return [seg.lower() for seg in re.split(r"[\s_]+", spaced) if seg]


def _check_prohibited_name(name: str, signals: ZoneSignals) -> None:
    segments = _name_segments(name)
    seg_set = set(segments)
    matched = seg_set & _PROHIBITED_SEGMENTS
    if matched:
        signals.prohibited = True
        for token in sorted(matched):
            signals.prohibited_reasons.append(f"name segment {token!r}")
        return
    for i in range(len(segments) - 1):
        pair = (segments[i], segments[i + 1])
        if pair in _PROHIBITED_PAIRS:
            signals.prohibited = True
            signals.prohibited_reasons.append(
                f"name pattern {pair[0]}_{pair[1]}"
            )
            return


def _check_cpc_markers(cpc: dict[str, Any] | None, signals: ZoneSignals) -> None:
    if not cpc:
        return
    if cpc.get("risk_level") == "critical":
        signals.prohibited = True
        signals.prohibited_reasons.append("CPC risk_level is critical")
    forbidden = cpc.get("forbidden_changes") or []
    for entry in forbidden:
        if not isinstance(entry, str):
            continue
        lowered = entry.lower()
        if any(tok in lowered for tok in ("secret", "credential", "auth_token", "password")):
            signals.prohibited = True
            signals.prohibited_reasons.append(
                f"forbidden_changes mentions sensitive domain: {entry!r}"
            )
            return


def _check_imports(imports: list[str], signals: ZoneSignals) -> None:
    for statement in imports:
        if not isinstance(statement, str):
            continue
        for root in _PROHIBITED_IMPORT_ROOTS:
            if f"import {root}" in statement or f"from {root}" in statement:
                signals.prohibited = True
                signals.prohibited_reasons.append(
                    f"imports sensitive module {root!r}"
                )


def _check_string_literal_sql(source_text: str, signals: ZoneSignals) -> None:
    """Scan only ast.Constant string literals for SQL destructive patterns."""
    if not source_text:
        return
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant):
            continue
        if not isinstance(node.value, str):
            continue
        upper = node.value.upper()
        for pattern in _SQL_DESTRUCTIVE_PATTERNS:
            if pattern in upper:
                signals.destructive = True
                signals.destructive_reasons.append(
                    f"SQL pattern {pattern!r} in string literal"
                )


def _check_ast_calls(source_text: str, signals: ZoneSignals) -> None:
    if not source_text:
        return
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        method, receiver_root = _call_signature(node.func)
        if not method:
            continue
        if method in _DESTRUCTIVE_METHODS:
            signals.destructive = True
            signals.destructive_reasons.append(f"calls .{method}()")
        elif (
            method in _DESTRUCTIVE_BY_RECEIVER
            and receiver_root in _DESTRUCTIVE_RECEIVERS
        ):
            signals.destructive = True
            signals.destructive_reasons.append(
                f"calls {receiver_root}.{method}()"
            )
        elif method in _WRITE_METHODS:
            signals.writes = True
            signals.write_reasons.append(f"calls .{method}()")
        elif method in _READ_METHODS:
            signals.reads = True


def _call_signature(node: ast.AST) -> tuple[str, str]:
    """Return (method_name, receiver_root_name) for a call's func node."""
    if isinstance(node, ast.Attribute):
        method = node.attr
        receiver_root = _root_name(node.value)
        return method, receiver_root
    if isinstance(node, ast.Name):
        return node.id, ""
    return "", ""


def _root_name(node: ast.AST | None) -> str:
    if node is None:
        return ""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Call):
        return _root_name(node.func)
    if isinstance(node, ast.Attribute):
        return _root_name(node.value)
    return ""


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
