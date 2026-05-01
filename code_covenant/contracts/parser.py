"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contracts.parser                 ║
# ║ purpose:      Extract Code Purpose Contract blocks from      ║
# ║               Python or TypeScript source and parse each     ║
# ║               block into a dict keyed by field name.         ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - text: str (full source of a file)                        ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - list of (start_line, end_line, cpc_dict) for each block  ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on malformed CPC blocks                   ║
# ║   - Must preserve list item order                            ║
# ║   - Must be tolerant of width variations                     ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Line numbers in output are 1-based                       ║
# ║   - List fields always map to a list (possibly empty)        ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change the return shape of parse_first_cpc        ║
# ║   - Do not require a specific box width                      ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [accuracy] correct extraction of all CPC fields          ║
# ║   - [robustness] tolerate indented blocks and JSDoc prefixes ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contracts                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import re
from typing import Any

from code_covenant.contracts.model import LIST_FIELDS

_FIELD_RE = re.compile(r"^([a-z_][a-z0-9_]*)\s*:\s*(.*)$")
_LIST_ITEM_RE = re.compile(r"^-\s+(.*)$")
_TITLE_PREFIXES = ("CPC:", "MPC:")
_TOP_RE = re.compile(r"\u2554\u2550+\u2557")
_BOT_RE = re.compile(r"\u255a\u2550+\u255d")
_MID_RE = re.compile(r"\u2560\u2550+\u2563")


def _is_top_border(line: str) -> bool:
    return bool(_TOP_RE.search(line))


def _is_bottom_border(line: str) -> bool:
    return bool(_BOT_RE.search(line))


def _is_mid_border(line: str) -> bool:
    return bool(_MID_RE.search(line))


def find_cpc_blocks(text: str) -> list[tuple[int, int]]:
    """Return a list of (start_line, end_line) 1-based line ranges for each CPC block."""
    lines = text.splitlines()
    blocks: list[tuple[int, int]] = []
    start: int | None = None
    for i, line in enumerate(lines):
        if _is_top_border(line):
            start = i
        elif _is_bottom_border(line) and start is not None:
            blocks.append((start + 1, i + 1))
            start = None
    return blocks


def _extract_inner(line: str) -> str | None:
    """Return the text between the first and last ║ on this line, or None if not a content line."""
    first = line.find("║")
    last = line.rfind("║")
    if first == -1 or last == first:
        return None
    return line[first + 1 : last]


def _is_border(line: str) -> bool:
    return _is_top_border(line) or _is_bottom_border(line) or _is_mid_border(line)


def parse_cpc_block(block_lines: list[str]) -> dict[str, Any]:
    """Parse the lines of a single CPC block into a dict.

    block_lines includes the opening border, body lines, and closing border.
    Extra leading/trailing lines outside the borders are tolerated.
    """
    result: dict[str, Any] = {}
    current_field: str | None = None
    inside = False

    for raw in block_lines:
        if _is_border(raw):
            if _is_top_border(raw):
                inside = True
            if _is_bottom_border(raw):
                break
            continue
        if not inside:
            continue
        inner = _extract_inner(raw)
        if inner is None:
            continue
        stripped = inner.strip()

        if not stripped:
            current_field = None
            continue

        if any(stripped.startswith(p) for p in _TITLE_PREFIXES):
            continue

        list_match = _LIST_ITEM_RE.match(stripped)
        if list_match:
            item = list_match.group(1).strip()
            if current_field in LIST_FIELDS:
                result.setdefault(current_field, []).append(item)
            continue

        field_match = _FIELD_RE.match(stripped)
        if field_match:
            field_name = field_match.group(1)
            value = field_match.group(2).strip()
            if field_name in LIST_FIELDS:
                result[field_name] = []
                current_field = field_name
            else:
                result[field_name] = value
                current_field = field_name
            continue

        if current_field and current_field not in LIST_FIELDS:
            prev = result.get(current_field, "")
            result[current_field] = (prev + " " + stripped).strip()
            continue

        if current_field in LIST_FIELDS and result.get(current_field):
            last_item = result[current_field][-1]
            result[current_field][-1] = (last_item + " " + stripped).strip()

    return result


def parse_all_cpcs(text: str) -> list[tuple[int, int, dict[str, Any]]]:
    """Return every CPC block in the given text, with 1-based line ranges."""
    lines = text.splitlines()
    results: list[tuple[int, int, dict[str, Any]]] = []
    for start_line, end_line in find_cpc_blocks(text):
        block = lines[start_line - 1 : end_line]
        parsed = parse_cpc_block(block)
        results.append((start_line, end_line, parsed))
    return results


def parse_first_cpc(text: str) -> dict[str, Any] | None:
    """Return the first CPC block parsed from text, or None if none exists."""
    all_blocks = parse_all_cpcs(text)
    if not all_blocks:
        return None
    return all_blocks[0][2]
