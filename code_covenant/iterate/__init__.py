"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.iterate                          ║
# ║ purpose:      Single-target iterative runner subpackage.     ║
# ║               Exposes a loop that repeatedly asks an engine  ║
# ║               for a proposal against one file, gates each    ║
# ║               proposal, and stops at a merge, a budget, or   ║
# ║               an attempt cap. Reuses the gate's checkpoint   ║
# ║               and ledger for rollback and audit.             ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (namespace only)                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Re-exports of the iterate public API                     ║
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
# ║   - Do not re-export private helpers                         ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the surface minimal                       ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       iterate                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.iterate.runner import (
    IterationAttempt,
    IterationConfig,
    IterationResult,
    run_iteration,
)

__all__ = [
    "IterationAttempt",
    "IterationConfig",
    "IterationResult",
    "run_iteration",
]
