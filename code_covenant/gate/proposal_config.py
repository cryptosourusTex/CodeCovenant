"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate.proposal_config             ║
# ║ purpose:      Dataclasses for the proposal pipeline:         ║
# ║               ProposalConfig (every input the gate accepts)  ║
# ║               and ProposalResult (the aggregate record       ║
# ║               returned to the caller). Kept separate from    ║
# ║               pipeline.py so the orchestration file stays    ║
# ║               small and focused.                             ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (passive data shapes)                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - ProposalConfig and ProposalResult dataclasses            ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Field names must stay stable for callers and tests       ║
# ║   - Optional fields must default to None / empty             ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - dataclasses are pure data carriers; no behavior here     ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not rename fields without spec review                 ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one obvious shape file                         ║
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

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from code_covenant.llm import LLMAdapter
    from code_covenant.piranha.policy import UtilityPolicy
    from code_covenant.prediction import Predictor


@dataclass
class ProposalConfig:
    """All inputs for a single proposal evaluation."""

    target_path: Path
    after_source: str
    proposals_dir: Path
    ledger_path: Path
    test_command: str | None = None
    benchmark_command: str | None = None
    cwd: Path | None = None
    merge_mode: str = "review"
    rationale: str = ""
    timeout_s: float = 120.0
    run_id: str | None = None
    iteration_id: int | None = None
    parent_proposal_id: str | None = None
    engine_name: str | None = None
    prompt_template: str | None = None
    benchmark_history_path: Path | None = None
    prediction_summary: dict[str, Any] | None = None
    semantic_grader: "LLMAdapter | None" = None
    predictor: "Predictor | None" = None
    require_metric_improvement: bool = False
    minimize_metrics: frozenset[str] = field(default_factory=frozenset)
    utility_policy: "UtilityPolicy | None" = None
    require_process_confinement: bool = False
    mutation_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProposalResult:
    """Aggregate record returned to the caller."""

    target_path: Path
    module: str
    proposal_id: str
    folder: Path
    decision: str
    reason: str
    metrics: dict[str, Any]
    constraint_grades: list[dict[str, Any]]
    risk_grade: str
    diff: str
    merged: bool = False
    ledger_entry: dict[str, Any] = field(default_factory=dict)
