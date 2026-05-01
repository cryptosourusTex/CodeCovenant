"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.decanter.artifacts               ║
# ║ purpose:      Serialize the DECANTER output: write           ║
# ║               agent_native_map.json and the human-readable   ║
# ║               decanter_report.md under a configurable output ║
# ║               directory.                                     ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - candidates: list[HookCandidate]                          ║
# ║   - output_dir: Path                                         ║
# ║   - hook_proposals: dict module -> str snippet               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - agent_native_map.json path                               ║
# ║   - decanter_report.md path                                  ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must write only inside output_dir                        ║
# ║   - JSON must be stable-sorted                               ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - by_level keys are strings (JSON requirement)             ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes files under output_dir                            ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not write outside output_dir                          ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] readable report and stable JSON                ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       decanter                                       ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from code_covenant.decanter.levels import HOOK_LEVEL_DESCRIPTIONS, HOOK_LEVEL_NAMES
from code_covenant.decanter.scanner import HookCandidate, hook_candidate_to_dict


def write_agent_native_map(
    candidates: list[HookCandidate],
    output_dir: Path,
    *,
    source_label: str = "",
    hook_proposals: dict[str, str] | None = None,
) -> Path:
    """Write agent_native_map.json and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = build_agent_native_payload(
        candidates, source_label=source_label, hook_proposals=hook_proposals
    )
    path = output_dir / "agent_native_map.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def build_agent_native_payload(
    candidates: list[HookCandidate],
    *,
    source_label: str = "",
    hook_proposals: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Return the JSON-serialisable shape of agent_native_map.json."""
    proposals = hook_proposals or {}
    level_counts: Counter[int] = Counter()
    for candidate in candidates:
        level_counts[candidate.hook_level] += 1
    return {
        "version": "1.0",
        "source": source_label,
        "total_candidates": len(candidates),
        "by_level": {str(level): level_counts.get(level, 0) for level in HOOK_LEVEL_NAMES},
        "level_names": {str(level): name for level, name in HOOK_LEVEL_NAMES.items()},
        "level_descriptions": {
            str(level): desc for level, desc in HOOK_LEVEL_DESCRIPTIONS.items()
        },
        "candidates": [
            _candidate_with_proposal(candidate, proposals) for candidate in candidates
        ],
        "prohibited_zones": [
            {
                "module": c.module,
                "file": str(c.file_path),
                "reasons": list(c.prohibited_reasons),
            }
            for c in candidates
            if c.prohibited
        ],
        "tool_surface_candidates": sorted(
            c.module for c in candidates if c.tool_surface_candidate
        ),
    }


def write_decanter_report(
    candidates: list[HookCandidate],
    output_dir: Path,
    *,
    source_label: str = "",
) -> Path:
    """Write decanter_report.md and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    body = format_decanter_report(candidates, source_label=source_label)
    path = output_dir / "decanter_report.md"
    path.write_text(body, encoding="utf-8")
    return path


def format_decanter_report(
    candidates: list[HookCandidate],
    *,
    source_label: str = "",
) -> str:
    """Render the human-readable DECANTER report as markdown."""
    level_counts: Counter[int] = Counter()
    for candidate in candidates:
        level_counts[candidate.hook_level] += 1
    lines: list[str] = [
        "# DECANTER Report",
        "",
        f"**Source:** `{source_label}`" if source_label else "",
        f"**Candidates scanned:** {len(candidates)}",
        "",
        "## Hook level summary",
    ]
    for level, name in HOOK_LEVEL_NAMES.items():
        lines.append(f"- level {level} ({name}): {level_counts.get(level, 0)}")
    lines.append("")
    lines.extend(_section_prohibited(candidates))
    lines.extend(_section_destructive(candidates))
    lines.extend(_section_tool_surface(candidates))
    lines.extend(_section_passive_hook_ready(candidates))
    return "\n".join(line for line in lines if line is not None) + "\n"


def _candidate_with_proposal(
    candidate: HookCandidate, proposals: dict[str, str]
) -> dict[str, Any]:
    entry = hook_candidate_to_dict(candidate)
    suggestion = proposals.get(candidate.module)
    entry["passive_hook_suggestion"] = suggestion
    return entry


def _section_prohibited(candidates: list[HookCandidate]) -> list[str]:
    flagged = [c for c in candidates if c.prohibited]
    if not flagged:
        return ["## Prohibited zones", "- (none)", ""]
    lines = ["## Prohibited zones"]
    for c in flagged:
        lines.append(f"- `{c.module}` — {', '.join(c.prohibited_reasons) or 'unspecified'}")
    lines.append("")
    return lines


def _section_destructive(candidates: list[HookCandidate]) -> list[str]:
    flagged = [c for c in candidates if c.destructive and not c.prohibited]
    if not flagged:
        return ["## Destructive sections", "- (none)", ""]
    lines = ["## Destructive sections"]
    for c in flagged:
        lines.append(f"- `{c.module}` — {', '.join(c.destructive_reasons) or 'unspecified'}")
    lines.append("")
    return lines


def _section_tool_surface(candidates: list[HookCandidate]) -> list[str]:
    flagged = sorted(
        (c for c in candidates if c.tool_surface_candidate),
        key=lambda c: c.module,
    )
    if not flagged:
        return ["## Tool-surface candidates", "- (none)", ""]
    lines = ["## Tool-surface candidates"]
    for c in flagged:
        lines.append(
            f"- `{c.module}` — level {c.hook_level} ({c.hook_level_name})"
        )
    lines.append("")
    return lines


def _section_passive_hook_ready(candidates: list[HookCandidate]) -> list[str]:
    flagged = [c for c in candidates if c.passive_hook_safe]
    if not flagged:
        return ["## Passive-hook-ready sections", "- (none)", ""]
    lines = ["## Passive-hook-ready sections", f"- total: {len(flagged)}"]
    by_level: dict[int, int] = Counter(c.hook_level for c in flagged)
    for level in sorted(by_level):
        lines.append(f"- level {level}: {by_level[level]}")
    lines.append("")
    return lines
