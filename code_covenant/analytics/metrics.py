"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.analytics.metrics                ║
# ║ purpose:      Pull scalar metric readings out of benchmark   ║
# ║               stdout. Convention: any line matching          ║
# ║               'METRIC: <name> <value>' contributes to the    ║
# ║               proposal's metric_after field in the ledger.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Arbitrary stdout text                                    ║
# ║   - Optional gate_result dicts from metrics.json             ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - dict[str, float] of parsed metrics                       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never raise on malformed input                      ║
# ║   - Must preserve last-wins semantics when a metric name     ║
# ║     appears more than once                                   ║
# ║   - Values that do not parse as float are skipped            ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Returned dict contains only floats                       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not coerce non-numeric values silently                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] tolerate noisy output                       ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       analytics                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import re
from typing import Any

_METRIC_RE = re.compile(r"^\s*METRIC:\s*([A-Za-z_][A-Za-z0-9_]*)\s+(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*$")


def parse_metric_lines(text: str) -> dict[str, float]:
    """Return {name: value} for every METRIC line in text. Last occurrence wins."""
    result: dict[str, float] = {}
    if not isinstance(text, str) or not text:
        return result
    for line in text.splitlines():
        match = _METRIC_RE.match(line)
        if not match:
            continue
        name = match.group(1)
        try:
            value = float(match.group(2))
        except ValueError:
            continue
        result[name] = value
    return result


def extract_metrics_from_gate_stdout(
    gate_result: dict[str, Any] | None,
) -> dict[str, float]:
    """Parse metrics from either the full stdout or the stdout_tail of a gate dict."""
    if not gate_result:
        return {}
    text = gate_result.get("stdout") or gate_result.get("stdout_tail") or ""
    return parse_metric_lines(text)


def metrics_delta(
    before: dict[str, float] | None, after: dict[str, float] | None
) -> dict[str, float]:
    """Return per-metric deltas for keys present in both dicts."""
    if not before or not after:
        return {}
    return {
        key: after[key] - before[key]
        for key in before
        if key in after
    }
