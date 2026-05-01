"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.brief_markdown         ║
# ║ purpose:      Render the morning_brief.md document for a     ║
# ║               completed portfolio run. Pure formatters that  ║
# ║               take already-aggregated data from brief.py and ║
# ║               produce the human-readable markdown sections.  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - targets, attempts, heatmap, analytics dicts              ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - str markdown document                                    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not mutate the input dicts                          ║
# ║   - Must be deterministic for identical input                ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every section prints at least one bullet (empty lists    ║
# ║     emit a '(none)' marker)                                  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not remove the recommended-next-run section           ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable brief with consistent sections        ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from code_covenant.portfolio.inventory import TargetRecord


def build_brief_markdown(
    targets: list[TargetRecord],
    attempts: list[dict[str, Any]],
    heatmap: dict[str, Any],
    analytics: dict[str, Any],
    *,
    started_at: str,
    ended_at: str,
    duration_s: float,
) -> str:
    """Render the full morning brief markdown."""
    totals = _decision_totals(attempts)
    lines: list[str] = [
        "# Portfolio Morning Brief",
        "",
        f"- **Started:** {started_at}",
        f"- **Ended:**   {ended_at}",
        f"- **Elapsed:** {duration_s:.1f}s",
        f"- **Targets known:** {len(targets)}",
        f"- **Targets visited:** {len(heatmap['targets_visited'])}",
        f"- **Attempts:** {len(attempts)}",
        f"- **Merges:** {totals['merge']}"
        f"   **Reviews:** {totals['review']}"
        f"   **Rejects:** {totals['reject']}"
        f"   **Engine errors:** {totals['engine_error']}",
        "",
        "## Top wins",
        *_top_line_items(attempts, positive=True),
        "",
        "## Top failures",
        *_top_line_items(attempts, positive=False),
        "",
        "## Failure dimensions",
        *_dimension_lines(heatmap),
        "",
        "## Engine comparison",
        *_engine_comparison_lines(heatmap, attempts),
        "",
        "## Hard-nut candidates",
        *_hard_nut_lines(attempts),
        "",
        "## Contract and test weaknesses",
        *_contract_weakness_lines(heatmap),
        "",
        "## Prompt performance",
        *_engine_summary_lines(analytics),
        "",
        "## Not yet visited",
        *_not_visited_lines(targets, heatmap),
        "",
        "## Recommended next run",
        *_next_run_lines(targets, heatmap, attempts),
        "",
    ]
    return "\n".join(lines) + "\n"


def _decision_totals(attempts: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"merge": 0, "review": 0, "reject": 0, "engine_error": 0}
    for attempt in attempts:
        if not attempt.get("engine_ok", False):
            counts["engine_error"] += 1
            continue
        decision = attempt.get("decision")
        if decision in counts:
            counts[decision] += 1
    return counts


def _top_line_items(
    attempts: list[dict[str, Any]], *, positive: bool
) -> list[str]:
    counter: Counter[str] = Counter()
    wanted = "merge" if positive else "reject"
    for attempt in attempts:
        if attempt.get("decision") == wanted:
            counter[attempt["target_module"]] += 1
    if not counter:
        return ["- (none)"]
    return [f"- {module}: {count}" for module, count in counter.most_common(5)]


def _dimension_lines(heatmap: dict[str, Any]) -> list[str]:
    totals = heatmap["dimensions_total"]
    if not totals:
        return ["- (none)"]
    sorted_items = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    return [f"- {dim}: {count}" for dim, count in sorted_items]


def _engine_summary_lines(analytics: dict[str, Any]) -> list[str]:
    if not analytics:
        return ["- (no attempts)"]
    return [
        f"- prompt {prompt_id} ({row['engine']}): "
        f"{row['attempts']} attempts, "
        f"{row['merges']} merges, "
        f"{row['rejects']} rejects, "
        f"{row['engine_errors']} engine errors"
        for prompt_id, row in sorted(analytics.items())
    ]


def _not_visited_lines(
    targets: list[TargetRecord], heatmap: dict[str, Any]
) -> list[str]:
    visited = set(heatmap["targets_visited"])
    missing = sorted(t.module for t in targets if t.module not in visited)
    if not missing:
        return ["- (every target visited at least once)"]
    return [f"- {module}" for module in missing]


def _engine_comparison_lines(
    heatmap: dict[str, Any], attempts: list[dict[str, Any]]
) -> list[str]:
    per_engine = heatmap.get("per_engine", {})
    engine_totals: Counter[str] = Counter()
    engine_merges: Counter[str] = Counter()
    engine_rejects: Counter[str] = Counter()
    for attempt in attempts:
        engine = attempt.get("engine", "unknown")
        engine_totals[engine] += 1
        if attempt.get("decision") == "merge":
            engine_merges[engine] += 1
        elif attempt.get("decision") == "reject":
            engine_rejects[engine] += 1
    if not engine_totals:
        return ["- (no engine activity)"]
    lines: list[str] = []
    for engine, total in sorted(engine_totals.items()):
        dims = per_engine.get(engine, {})
        top_dim = _top_dimension(dims)
        lines.append(
            f"- {engine}: {total} attempts, "
            f"{engine_merges[engine]} merges, "
            f"{engine_rejects[engine]} rejects"
            + (f" (top failure: {top_dim})" if top_dim else "")
        )
    return lines


def _hard_nut_lines(attempts: list[dict[str, Any]]) -> list[str]:
    rejects_by_target: Counter[str] = Counter()
    for attempt in attempts:
        if attempt.get("decision") == "reject":
            rejects_by_target[attempt["target_module"]] += 1
    hard = [(m, c) for m, c in rejects_by_target.items() if c >= 3]
    if not hard:
        return ["- (no target has 3+ rejections yet)"]
    hard.sort(key=lambda mc: (-mc[1], mc[0]))
    return [
        f"- {module}: {count} rejections — candidate for focused follow-up"
        for module, count in hard[:10]
    ]


def _contract_weakness_lines(heatmap: dict[str, Any]) -> list[str]:
    per_target = heatmap.get("per_target", {})
    flagged: list[tuple[str, int, str]] = []
    for module, dims in per_target.items():
        invalid = dims.get("after_cpc_invalid", 0)
        dropped = dims.get("constraint_drop", 0)
        partial = dims.get("constraint_partial", 0)
        score = invalid * 3 + dropped * 2 + partial
        if score >= 2:
            driver = _dominant_contract_driver(invalid, dropped, partial)
            flagged.append((module, score, driver))
    if not flagged:
        return ["- (no contract or test weaknesses detected)"]
    flagged.sort(key=lambda row: (-row[1], row[0]))
    return [
        f"- {module}: weakness score {score} (driver: {driver})"
        for module, score, driver in flagged[:10]
    ]


def _next_run_lines(
    targets: list[TargetRecord],
    heatmap: dict[str, Any],
    attempts: list[dict[str, Any]],
) -> list[str]:
    visited = set(heatmap.get("targets_visited", []))
    unvisited = [t for t in targets if t.module not in visited]
    rejects = sum(1 for a in attempts if a.get("decision") == "reject")
    merges = sum(1 for a in attempts if a.get("decision") == "merge")
    if unvisited:
        return [
            "- **Survey Run** — "
            f"{len(unvisited)} target(s) still unvisited; broaden coverage first."
        ]
    if rejects >= max(merges, 3):
        return [
            "- **Hard-Nut Run** — "
            "rejection count dominates; focus on destructive or resistant targets."
        ]
    if merges:
        return [
            "- **Harvest Run** — "
            "recent merges indicate easy wins; follow the best lineages next."
        ]
    return ["- **Research-Only Run** — gather more data before merging changes."]


def _top_dimension(counts: dict[str, int]) -> str:
    if not counts:
        return ""
    dim, _count = max(counts.items(), key=lambda kv: kv[1])
    return dim


def _dominant_contract_driver(invalid: int, dropped: int, partial: int) -> str:
    if invalid >= dropped and invalid >= partial:
        return "after_cpc_invalid"
    if dropped >= partial:
        return "constraint_drop"
    return "constraint_partial"
