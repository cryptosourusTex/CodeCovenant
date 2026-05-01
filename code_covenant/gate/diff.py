"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.diff                        ║
# ║ purpose:      Produce a unified diff and a compact summary   ║
# ║               (lines added, lines removed) for a before      ║
# ║               and after source pair. Output is plain text    ║
# ║               suitable for storing in a proposal folder.     ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - before: str                                              ║
# ║   - after: str                                               ║
# ║   - from_file / to_file: labels                              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - str unified diff                                         ║
# ║   - dict summary with added/removed/unchanged line counts    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Summary must count the diff, not the file (header lines  ║
# ║     do not inflate totals)                                   ║
# ║   - Must not raise on empty inputs                           ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - added + removed == 0 iff before == after                 ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not switch to a non-unified diff format               ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] canonical diff output                          ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import difflib
from typing import Any


def unified_diff(
    before: str,
    after: str,
    *,
    from_file: str = "before",
    to_file: str = "after",
) -> str:
    """Return a unified diff string comparing before and after."""
    before_lines = before.splitlines(keepends=True)
    after_lines = after.splitlines(keepends=True)
    diff_iter = difflib.unified_diff(
        before_lines,
        after_lines,
        fromfile=from_file,
        tofile=to_file,
        lineterm="",
    )
    return "\n".join(diff_iter)


def diff_summary(before: str, after: str) -> dict[str, Any]:
    """Return a summary dict: lines added, removed, and identical status."""
    before_lines = before.splitlines()
    after_lines = after.splitlines()
    matcher = difflib.SequenceMatcher(a=before_lines, b=after_lines, autojunk=False)
    added = 0
    removed = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "replace":
            removed += i2 - i1
            added += j2 - j1
        elif tag == "delete":
            removed += i2 - i1
        elif tag == "insert":
            added += j2 - j1
    return {
        "lines_added": added,
        "lines_removed": removed,
        "identical": before == after,
        "before_line_count": len(before_lines),
        "after_line_count": len(after_lines),
    }
