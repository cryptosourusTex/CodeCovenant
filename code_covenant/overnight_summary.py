"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.overnight_summary                ║
# ║ purpose:      Render the markdown summary written at the end ║
# ║               of an overnight orchestrator run. Pure         ║
# ║               formatter; no I/O beyond returning a string.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Aggregated counts and paths from run_overnight           ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - str markdown document                                    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on partial inputs                         ║
# ║   - Output is deterministic for identical input              ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - All path values are rendered as absolute strings         ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not omit the "Where to look" footer                   ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] obvious sections                               ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       overnight                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


def render_summary(
    *,
    source_root: Path,
    sandbox_root: Path,
    deadline: datetime,
    started: datetime,
    ended: datetime,
    engine_kind: str,
    engine_command: str,
    benchmark_command: str | None,
    require_metric_improvement: bool,
    minimize_metrics: frozenset[str],
    contractize_files: int,
    decanter_count: int,
    attempts: int,
    merges: int,
    recommendation_kind: str,
    recommendation_rationale: str,
    analysis_dir: Path,
    annotated_dir: Path,
    proposals_dir: Path,
    ledger_path: Path,
    analytics_dir: Path,
) -> str:
    duration_min = (ended - started).total_seconds() / 60.0
    return "\n".join(
        [
            "# Overnight Run Summary",
            "",
            f"- **Source:** `{source_root}`",
            f"- **Sandbox:** `{sandbox_root}`",
            f"- **Deadline:** {deadline.isoformat()}",
            f"- **Started:** {started.isoformat()}",
            f"- **Ended:** {ended.isoformat()}",
            f"- **Elapsed:** {duration_min:.1f} min",
            "",
            "## Pre-run analysis",
            f"- contractized files: {contractize_files}",
            f"- decanter candidates classified: {decanter_count}",
            "",
            "## Optimisation",
            f"- engine: {engine_kind} ({engine_command[:60]}...)",
            f"- benchmark: {(benchmark_command or 'none')[:60]}",
            f"- ratchet: require_metric_improvement={require_metric_improvement}, "
            f"minimize={sorted(minimize_metrics) or '(none)'}",
            f"- attempts: {attempts}",
            f"- merges:   {merges}",
            "",
            "## Recommended next run",
            f"- **kind:** {recommendation_kind}",
            f"- **rationale:** {recommendation_rationale}",
            "",
            "## Where to look",
            f"- analysis: `{analysis_dir}`",
            f"- annotated source: `{annotated_dir}`",
            f"- proposals: `{proposals_dir}`",
            f"- ledger: `{ledger_path}`",
            f"- analytics: `{analytics_dir}`",
            "",
        ]
    ) + "\n"


def to_json(payload: Any) -> str:
    """Stable, sorted JSON serialisation used by the inventory aggregate file."""
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
