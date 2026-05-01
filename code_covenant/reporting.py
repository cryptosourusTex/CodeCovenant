"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.reporting                        ║
# ║ purpose:      Shared library for the inventory and report    ║
# ║               CLIs. Scans a source tree, aggregates CPCs by  ║
# ║               cohort, risk, authority, source_basis, and     ║
# ║               language, and renders either a text table or   ║
# ║               a markdown report.                             ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - source_root: Path                                        ║
# ║   - targets: list[TargetRecord]                              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - InventoryScan records                                    ║
# ║   - Aggregate dicts                                          ║
# ║   - Formatted text (table or markdown)                       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not modify source files                             ║
# ║   - Must skip standard noise directories                     ║
# ║   - Aggregates must be deterministic                         ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - InventoryScan.targets is a subset of the scanned files   ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads files under source_root                            ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not swallow parse errors silently                     ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] small, obvious rendering helpers               ║
# ║   - [robustness] tolerate unreadable files                   ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       reporting                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from code_covenant.contracts.parser import parse_first_cpc
from code_covenant.portfolio.inventory import TargetRecord

_DEFAULT_EXCLUDES: tuple[str, ...] = (
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    ".pytest_cache",
    ".ruff_cache",
    "cpc_bad",
    "invalid",
    "tests",
)


@dataclass
class InventoryScan:
    """Everything a directory scan produced."""

    targets: list[TargetRecord] = field(default_factory=list)
    missing_cpc: list[Path] = field(default_factory=list)
    parse_errors: list[tuple[Path, str]] = field(default_factory=list)
    scanned: int = 0


def scan_source(
    source_root: Path,
    *,
    excludes: Iterable[str] | None = None,
) -> InventoryScan:
    """Walk source_root; classify every .py file as target/missing/parse-error."""
    excluded = tuple(_DEFAULT_EXCLUDES) + tuple(excludes or ())
    result = InventoryScan()
    for path in sorted(source_root.rglob("*.py")):
        if any(part in excluded for part in path.parts):
            continue
        result.scanned += 1
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            result.parse_errors.append((path, f"read error: {exc}"))
            continue
        cpc = parse_first_cpc(text)
        if not cpc or not cpc.get("module"):
            result.missing_cpc.append(path)
            continue
        result.targets.append(
            TargetRecord(
                module=str(cpc["module"]).strip(),
                file_path=path,
                cpc=cpc,
            )
        )
    return result


def aggregate_inventory(targets: list[TargetRecord]) -> dict[str, Any]:
    """Compute counts by cohort, super_cohort, risk, authority, source_basis, language."""
    return {
        "total": len(targets),
        "by_cohort": _count_field(targets, "cohort"),
        "by_super_cohort": _count_field(targets, "super_cohort"),
        "by_risk": _count_field(targets, "risk_level"),
        "by_authority": _count_field(targets, "authority"),
        "by_source_basis": _count_field(targets, "source_basis"),
        "by_language": _count_field(targets, "language"),
    }


def format_inventory_table(targets: list[TargetRecord]) -> str:
    """Return a fixed-width text table of every target."""
    if not targets:
        return "(no targets)\n"
    headers = ("MODULE", "FILE", "COHORT", "RISK", "AUTHORITY")
    rows = [
        (
            t.module,
            str(t.file_path),
            str(t.cpc.get("cohort", "")),
            str(t.cpc.get("risk_level", "")),
            str(t.cpc.get("authority", "")),
        )
        for t in targets
    ]
    widths = [
        min(60, max(len(headers[i]), *(len(r[i]) for r in rows)))
        for i in range(len(headers))
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    lines = [fmt.format(*headers)]
    for row in rows:
        truncated = tuple(_truncate(cell, widths[i]) for i, cell in enumerate(row))
        lines.append(fmt.format(*truncated))
    return "\n".join(lines) + "\n"


def target_to_dict(target: TargetRecord) -> dict[str, Any]:
    """Flatten a TargetRecord for JSON export."""
    return {
        "module": target.module,
        "file_path": str(target.file_path),
        "cpc": target.cpc,
    }


def format_aggregate_report(
    scan: InventoryScan,
    *,
    title: str = "Code Covenant Report",
    source_label: str = "",
) -> str:
    """Render a markdown report summarising cohort, risk, and authority aggregates."""
    agg = aggregate_inventory(scan.targets)
    lines: list[str] = [f"# {title}", ""]
    if source_label:
        lines.append(f"**Source:** `{source_label}`")
    lines.extend(
        [
            f"**Files scanned:** {scan.scanned}",
            f"**Targets with CPC:** {agg['total']}",
            f"**Files without CPC:** {len(scan.missing_cpc)}",
            f"**Parse errors:** {len(scan.parse_errors)}",
            "",
        ]
    )
    lines.extend(_section("By cohort", agg["by_cohort"]))
    lines.extend(_section("By super cohort", agg["by_super_cohort"]))
    lines.extend(_section("By risk level", agg["by_risk"]))
    lines.extend(_section("By authority", agg["by_authority"]))
    lines.extend(_section("By source basis", agg["by_source_basis"]))
    lines.extend(_section("By language", agg["by_language"]))
    if scan.missing_cpc:
        lines.append("## Files without a CPC")
        lines.extend(f"- `{p}`" for p in scan.missing_cpc)
        lines.append("")
    if scan.parse_errors:
        lines.append("## Parse errors")
        lines.extend(f"- `{p}` — {reason}" for p, reason in scan.parse_errors)
        lines.append("")
    return "\n".join(lines)


def _count_field(targets: list[TargetRecord], field_name: str) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for target in targets:
        value = target.cpc.get(field_name, "")
        if isinstance(value, str) and value.strip():
            counter[value.strip()] += 1
    return dict(counter)


def _section(title: str, counts: dict[str, int]) -> list[str]:
    if not counts:
        return [f"## {title}", "- (none)", ""]
    sorted_items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [f"## {title}", *(f"- {k}: {v}" for k, v in sorted_items), ""]


def _truncate(value: str, width: int) -> str:
    if len(value) <= width:
        return value
    if width <= 3:
        return value[:width]
    return value[: width - 3] + "..."
