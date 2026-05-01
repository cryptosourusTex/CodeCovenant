"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.analytics.recommendations        ║
# ║ purpose:      Read a full ledger and recommend the next run  ║
# ║               type: Harvest, Survey, Hard-Nut, Research,     ║
# ║               Prompt-Tuning, or Engine-Comparison. Produces  ║
# ║               the payload written to recommended_next_run.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - ledger: list[dict]                                       ║
# ║   - Optional known_targets: set of modules in scope          ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - NextRunRecommendation                                    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never recommend a kind outside the spec vocabulary  ║
# ║   - Must be deterministic for identical ledger input         ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - target_modules is a subset of modules seen in the ledger ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add kinds without updating the spec               ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] reasoning string per recommendation            ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       analytics                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

RUN_KINDS: tuple[str, ...] = (
    "Harvest",
    "Survey",
    "Hard-Nut",
    "Research-Only",
    "Prompt-Tuning",
    "Engine-Comparison",
)


@dataclass
class NextRunRecommendation:
    """What the next run should look like, with a reason string."""

    kind: str
    rationale: str
    target_modules: list[str] = field(default_factory=list)
    suggested_engines: list[str] = field(default_factory=list)
    suggested_prompts: list[str] = field(default_factory=list)


def decide_next_run(
    ledger: list[dict[str, Any]],
    *,
    known_targets: set[str] | None = None,
) -> NextRunRecommendation:
    """Recommend the next run type based on the ledger's shape."""
    if not ledger:
        return NextRunRecommendation(
            kind="Research-Only",
            rationale="ledger is empty; start with a Research-Only pass to seed data.",
        )
    merges = [row for row in ledger if row.get("merged")]
    rejects = [row for row in ledger if row.get("decision") == "reject"]
    modules_seen: set[str] = {
        str(row["module"]) for row in ledger if isinstance(row.get("module"), str)
    }
    engines_seen: set[str] = {
        str(row["engine"]) for row in ledger if isinstance(row.get("engine"), str)
    }
    prompts_seen: set[str] = {
        str(row["prompt_template"])
        for row in ledger
        if isinstance(row.get("prompt_template"), str)
    }
    unvisited = sorted((known_targets or set()) - modules_seen)

    if unvisited:
        return NextRunRecommendation(
            kind="Survey",
            rationale=f"{len(unvisited)} target(s) are still unvisited; broaden coverage.",
            target_modules=unvisited[:20],
        )

    if rejects and len(rejects) >= max(len(merges), 3):
        hard_nuts = _top_reject_modules(rejects)
        return NextRunRecommendation(
            kind="Hard-Nut",
            rationale=(
                f"rejections ({len(rejects)}) dominate merges "
                f"({len(merges)}); focus on destructive or resistant targets."
            ),
            target_modules=hard_nuts,
        )

    if merges and len(engines_seen) < 2:
        return NextRunRecommendation(
            kind="Engine-Comparison",
            rationale=(
                "only one engine has produced merges; schedule a comparison run "
                "to evaluate alternatives."
            ),
            suggested_engines=sorted(engines_seen | {"codex", "claude-code"}),
        )

    if merges and len(prompts_seen) < 2:
        return NextRunRecommendation(
            kind="Prompt-Tuning",
            rationale=(
                "only one prompt template has produced merges; vary prompt "
                "strategies next."
            ),
            suggested_prompts=sorted(prompts_seen),
        )

    if merges:
        best = _top_merge_modules(merges)
        return NextRunRecommendation(
            kind="Harvest",
            rationale=(
                "merges are accumulating; chase best lineages with a "
                "Harvest pass."
            ),
            target_modules=best,
        )

    return NextRunRecommendation(
        kind="Research-Only",
        rationale="no merges and no reject dominance; keep gathering data.",
    )


def _top_reject_modules(rejects: list[dict[str, Any]]) -> list[str]:
    counter: Counter[str] = Counter()
    for row in rejects:
        module = row.get("module")
        if isinstance(module, str):
            counter[module] += 1
    return [module for module, _count in counter.most_common(10)]


def _top_merge_modules(merges: list[dict[str, Any]]) -> list[str]:
    counter: Counter[str] = Counter()
    for row in merges:
        module = row.get("module")
        if isinstance(module, str):
            counter[module] += 1
    return [module for module, _count in counter.most_common(10)]
