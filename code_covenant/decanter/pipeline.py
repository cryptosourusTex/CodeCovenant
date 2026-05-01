"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.decanter.pipeline                ║
# ║ purpose:      Orchestrate a DECANTER pass: scan the source   ║
# ║               tree, classify each section, build passive     ║
# ║               observation suggestions, and emit the output   ║
# ║               artifacts. Never mutates the source tree.      ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - config: DecanterConfig                                   ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - DecanterResult summarising the run                       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never edit the target source                        ║
# ║   - Must return a non-empty result only if scan succeeded    ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output directory contains both artifact files after run  ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Reads files under source_root                            ║
# ║   - Writes files under output_dir                            ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add a mode that inserts hooks inline              ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] thin orchestration                             ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       decanter                                       ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from code_covenant.decanter.artifacts import (
    write_agent_native_map,
    write_decanter_report,
)
from code_covenant.decanter.proposer import propose_passive_hook
from code_covenant.decanter.scanner import HookCandidate, scan_source


@dataclass
class DecanterConfig:
    """Inputs for a single DECANTER pass."""

    source_root: Path
    output_dir: Path
    excludes: tuple[str, ...] = ()


@dataclass
class DecanterResult:
    """Aggregate DECANTER run output."""

    candidates: list[HookCandidate] = field(default_factory=list)
    hook_proposals: dict[str, str] = field(default_factory=dict)
    agent_native_map_path: Path | None = None
    report_path: Path | None = None


def run_decanter(config: DecanterConfig) -> DecanterResult:
    """Scan, classify, propose passive hooks, and emit artifacts."""
    config.output_dir.mkdir(parents=True, exist_ok=True)
    candidates = scan_source(config.source_root, excludes=config.excludes)
    proposals: dict[str, str] = {}
    for candidate in candidates:
        snippet = propose_passive_hook(candidate)
        if snippet is not None:
            proposals[candidate.module] = snippet
    map_path = write_agent_native_map(
        candidates,
        config.output_dir,
        source_label=str(config.source_root),
        hook_proposals=proposals,
    )
    report_path = write_decanter_report(
        candidates, config.output_dir, source_label=str(config.source_root)
    )
    return DecanterResult(
        candidates=candidates,
        hook_proposals=proposals,
        agent_native_map_path=map_path,
        report_path=report_path,
    )
