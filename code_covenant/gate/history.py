"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.history                     ║
# ║ purpose:      Append one TSV row per proposal to             ║
# ║               benchmark_history.tsv so the analytics layer   ║
# ║               can plot benchmark behavior over time. Writes  ║
# ║               a header on first write, then one row per      ║
# ║               proposal that ran a benchmark gate.            ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - path: Path to benchmark_history.tsv                      ║
# ║   - entry: dict of the standard column values                ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - None (side effect: file written)                         ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never rewrite existing lines                        ║
# ║   - Must create parent directories as needed                 ║
# ║   - Column order must stay stable across writes              ║
# ║   - Must escape tabs and newlines embedded in string values  ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Each written line has exactly len(COLUMNS) tab-separated ║
# ║     fields                                                   ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Appends to the benchmark history file                    ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not remove or reorder existing columns without a      ║
# ║     migration note in the analytics spec                     ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [durability] crash-safe append-only record               ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

COLUMNS: tuple[str, ...] = (
    "timestamp",
    "run_id",
    "iteration_id",
    "proposal_id",
    "module",
    "target",
    "benchmark_ok",
    "exit_code",
    "duration_s",
    "error",
    "stdout_tail",
)


def append_benchmark_row(path: Path, entry: dict[str, Any]) -> None:
    """Append one TSV row to path. Writes the column header on first write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    row = "\t".join(_format_cell(entry.get(col)) for col in COLUMNS) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        if new_file:
            handle.write("\t".join(COLUMNS) + "\n")
        handle.write(row)


def read_benchmark_history(path: Path) -> list[dict[str, str]]:
    """Read a benchmark_history.tsv file back into a list of dicts."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return []
    header = lines[0].split("\t")
    rows: list[dict[str, str]] = []
    for raw in lines[1:]:
        if not raw.strip():
            continue
        values = raw.split("\t")
        rows.append({header[i]: values[i] if i < len(values) else "" for i in range(len(header))})
    return rows


def _format_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value)
    return text.replace("\t", " ").replace("\n", " ").replace("\r", " ")
