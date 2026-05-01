"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.analytics.artifacts              ║
# ║ purpose:      Serialise Phase 11 artifacts to disk:          ║
# ║               engine_comparison.json, pareto_frontier.json,  ║
# ║               noise_floor_report.json, and                   ║
# ║               recommended_next_run.yaml. YAML is emitted as  ║
# ║               a flat key/value document (no external dep).   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Payload dicts/records + output_dir                       ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Paths to each written artifact                           ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must write only inside output_dir                        ║
# ║   - JSON must be stable-sorted                               ║
# ║   - YAML must round-trip back through simple parsers         ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Every writer creates parent directories if absent        ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Writes files under output_dir                            ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a YAML dep without spec review                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] flat, diffable artifact contents               ║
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

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from code_covenant.analytics.noise_floor import NoiseFloorVerdict
from code_covenant.analytics.pareto import ParetoPoint
from code_covenant.analytics.recommendations import NextRunRecommendation


def build_engine_comparison(
    ledger: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarise per-engine performance across a ledger."""
    totals: Counter[str] = Counter()
    merges: Counter[str] = Counter()
    rejects: Counter[str] = Counter()
    reviews: Counter[str] = Counter()
    engine_errors: Counter[str] = Counter()
    durations: dict[str, list[float]] = defaultdict(list)
    for row in ledger:
        engine = row.get("engine") or "unknown"
        totals[engine] += 1
        decision = row.get("decision")
        if row.get("merged"):
            merges[engine] += 1
        elif decision == "reject":
            rejects[engine] += 1
        elif decision == "review":
            reviews[engine] += 1
        if not row.get("compile_ok", True):
            engine_errors[engine] += 1
    summary: dict[str, Any] = {}
    for engine, total in sorted(totals.items()):
        merge_rate = merges[engine] / total if total else 0.0
        reject_rate = rejects[engine] / total if total else 0.0
        summary[engine] = {
            "attempts": total,
            "merges": merges[engine],
            "reviews": reviews[engine],
            "rejects": rejects[engine],
            "engine_errors": engine_errors[engine],
            "merge_rate": round(merge_rate, 4),
            "reject_rate": round(reject_rate, 4),
        }
    return summary


def write_engine_comparison(
    ledger: list[dict[str, Any]], output_dir: Path
) -> Path:
    """Write engine_comparison.json, return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = build_engine_comparison(ledger)
    path = output_dir / "engine_comparison.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_pareto_frontier(
    points: list[ParetoPoint], output_dir: Path
) -> Path:
    """Write pareto_frontier.json, return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "points": [
            {
                "proposal_id": p.proposal_id,
                "metrics": p.metrics,
                "on_frontier": p.on_frontier,
                "dominates": sorted(p.dominates),
                "dominated_by": sorted(p.dominated_by),
            }
            for p in points
        ],
        "frontier_ids": sorted(p.proposal_id for p in points if p.on_frontier),
        "total": len(points),
    }
    path = output_dir / "pareto_frontier.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_noise_floor_report(
    verdicts: dict[str, NoiseFloorVerdict], output_dir: Path
) -> Path:
    """Write noise_floor_report.json, return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "verdicts": {
            key: {
                "verdict": v.verdict,
                "baseline_mean": v.baseline_mean,
                "candidate_mean": v.candidate_mean,
                "baseline_stddev": v.baseline_stddev,
                "candidate_stddev": v.candidate_stddev,
                "delta": v.delta,
                "confidence": v.confidence,
                "samples": v.samples,
            }
            for key, v in verdicts.items()
        },
        "total": len(verdicts),
    }
    path = output_dir / "noise_floor_report.json"
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def write_recommended_next_run(
    recommendation: NextRunRecommendation, output_dir: Path
) -> Path:
    """Write recommended_next_run.yaml as a flat, dependency-free document."""
    output_dir.mkdir(parents=True, exist_ok=True)
    body = _render_simple_yaml(
        {
            "kind": recommendation.kind,
            "rationale": recommendation.rationale,
            "target_modules": list(recommendation.target_modules),
            "suggested_engines": list(recommendation.suggested_engines),
            "suggested_prompts": list(recommendation.suggested_prompts),
        }
    )
    path = output_dir / "recommended_next_run.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def _render_simple_yaml(data: dict[str, Any]) -> str:
    lines: list[str] = []
    for key in sorted(data):
        value = data[key]
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
                continue
            lines.append(f"{key}:")
            for item in value:
                lines.append(f"  - {_yaml_scalar(item)}")
        else:
            lines.append(f"{key}: {_yaml_scalar(value)}")
    return "\n".join(lines) + "\n"


def _yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if any(ch in text for ch in (":", "#", "-", "?", "&", "*", "!", "|", ">", "%", "\n", "\"", "'")):
        escaped = text.replace("\"", "\\\"")
        return f"\"{escaped}\""
    return text
