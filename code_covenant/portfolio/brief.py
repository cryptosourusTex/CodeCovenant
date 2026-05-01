"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.brief                  ║
# ║ purpose:      Aggregate portfolio-run data and write the     ║
# ║               three artifacts: morning_brief.md (rendered by ║
# ║               brief_markdown), failure_heatmap.json, and     ║
# ║               prompt_analytics.json.                         ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - output_dir: Path                                         ║
# ║   - targets: list[TargetRecord]                              ║
# ║   - attempts: list[dict]                                     ║
# ║   - started_at, ended_at, duration_s                         ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - dict mapping artifact names to their written paths       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must write every artifact even when attempts is empty    ║
# ║   - Must aggregate failures by dimension and engine          ║
# ║   - Must list unvisited targets                              ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - JSON artifacts are deterministic given identical input   ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes files under output_dir                            ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not write files outside output_dir                    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] thin aggregation + delegation to markdown      ║
# ║   - [durability] stable JSON shapes for tooling              ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from code_covenant.portfolio.brief_markdown import build_brief_markdown
from code_covenant.portfolio.inventory import TargetRecord


def write_brief_artifacts(
    *,
    output_dir: Path,
    targets: list[TargetRecord],
    attempts: list[dict[str, Any]],
    started_at: str,
    ended_at: str,
    duration_s: float,
) -> dict[str, Path]:
    """Write morning_brief.md, failure_heatmap.json, and prompt_analytics.json."""
    output_dir.mkdir(parents=True, exist_ok=True)
    brief_path = output_dir / "morning_brief.md"
    heatmap_path = output_dir / "failure_heatmap.json"
    analytics_path = output_dir / "prompt_analytics.json"

    heatmap = _build_heatmap(targets, attempts)
    analytics = _build_prompt_analytics(attempts)
    brief = build_brief_markdown(
        targets, attempts, heatmap, analytics,
        started_at=started_at, ended_at=ended_at, duration_s=duration_s,
    )

    brief_path.write_text(brief, encoding="utf-8")
    heatmap_path.write_text(
        json.dumps(heatmap, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    analytics_path.write_text(
        json.dumps(analytics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "brief": brief_path,
        "heatmap": heatmap_path,
        "analytics": analytics_path,
    }


def _build_heatmap(
    targets: list[TargetRecord], attempts: list[dict[str, Any]]
) -> dict[str, Any]:
    dim_counts: Counter[str] = Counter()
    per_target: dict[str, Counter[str]] = defaultdict(Counter)
    per_engine: dict[str, Counter[str]] = defaultdict(Counter)
    for attempt in attempts:
        for dim in attempt.get("failure_dimensions", []):
            dim_counts[dim] += 1
            per_target[attempt["target_module"]][dim] += 1
            per_engine[attempt.get("engine", "unknown")][dim] += 1
    return {
        "dimensions_total": dict(dim_counts),
        "per_target": {m: dict(c) for m, c in sorted(per_target.items())},
        "per_engine": {e: dict(c) for e, c in sorted(per_engine.items())},
        "targets_known": sorted(t.module for t in targets),
        "targets_visited": sorted({a["target_module"] for a in attempts}),
    }


def _build_prompt_analytics(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    by_prompt: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "attempts": 0,
            "merges": 0,
            "reviews": 0,
            "rejects": 0,
            "engine_errors": 0,
            "total_duration_s": 0.0,
            "dimension_counts": Counter(),
            "engine": "",
        }
    )
    for attempt in attempts:
        prompt_id = attempt.get("prompt_id") or "unknown_prompt"
        row = by_prompt[prompt_id]
        row["attempts"] += 1
        row["engine"] = attempt.get("engine", "unknown")
        row["total_duration_s"] += attempt.get("duration_s", 0.0)
        if not attempt.get("engine_ok", False):
            row["engine_errors"] += 1
        decision = attempt.get("decision")
        if decision == "merge":
            row["merges"] += 1
        elif decision == "review":
            row["reviews"] += 1
        elif decision == "reject":
            row["rejects"] += 1
        for dim in attempt.get("failure_dimensions", []):
            row["dimension_counts"][dim] += 1
    result: dict[str, Any] = {}
    for prompt_id, row in by_prompt.items():
        avg = row["total_duration_s"] / max(row["attempts"], 1)
        result[prompt_id] = {
            "engine": row["engine"],
            "attempts": row["attempts"],
            "merges": row["merges"],
            "reviews": row["reviews"],
            "rejects": row["rejects"],
            "engine_errors": row["engine_errors"],
            "avg_duration_s": avg,
            "dimension_counts": dict(row["dimension_counts"]),
        }
    return result
