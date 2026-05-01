"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.gate                             ║
# ║ purpose:      Proposal gate subpackage. Evaluates a proposed ║
# ║               code change against compile, test, benchmark,  ║
# ║               and CPC-preservation gates, grades constraints ║
# ║               and risk, and emits a proposal folder and      ║
# ║               ledger entry with a merge/review/reject call.  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (namespace only)                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Re-exports of the public proposal-gate API               ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must keep the public surface narrow                      ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Re-exports originate from sibling modules only           ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not expose private helpers at the package root        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the surface minimal                       ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       gate                                           ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.gate.checkpoint import restore_checkpoint, save_checkpoint
from code_covenant.gate.diff import diff_summary, unified_diff
from code_covenant.gate.gates import GateResult, benchmark_gate, compile_gate, test_gate
from code_covenant.gate.grading import (
    ConstraintGrade,
    decide,
    grade_constraints,
    grade_risk,
)
from code_covenant.gate.ledger import append_ledger_entry, read_ledger
from code_covenant.gate.pipeline import (
    ProposalConfig,
    ProposalResult,
    evaluate_proposal,
    rollback_proposal,
)

__all__ = [
    "ConstraintGrade",
    "GateResult",
    "ProposalConfig",
    "ProposalResult",
    "append_ledger_entry",
    "benchmark_gate",
    "compile_gate",
    "decide",
    "diff_summary",
    "evaluate_proposal",
    "grade_constraints",
    "grade_risk",
    "read_ledger",
    "restore_checkpoint",
    "rollback_proposal",
    "save_checkpoint",
    "test_gate",
    "unified_diff",
]
