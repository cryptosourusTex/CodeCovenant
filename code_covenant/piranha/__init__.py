"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha                          ║
# ║ purpose:      Piranha Lab subpackage. Runs aggressive,       ║
# ║               sandbox-only optimization cycles against a     ║
# ║               materialised copy of a project. Preserves the  ║
# ║               ledger, champion / challenger state per target ║
# ║               and a best / worst lineage summary.            ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (namespace only)                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Re-exports of the Piranha Lab public API                 ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not re-export helpers that could bypass the sandbox ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Re-exports originate from sibling modules only           ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not re-export destructive helpers without review      ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the surface minimal                       ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.piranha.champion import ChampionState, ChampionTable
from code_covenant.piranha.lab import LabConfig, LabResult, run_lab
from code_covenant.piranha.lineage import LineageNode, analyze_lineages
from code_covenant.piranha.sandbox import (
    SandboxConfig,
    SandboxError,
    SandboxLayout,
    materialize_sandbox,
    validate_contained,
)

__all__ = [
    "ChampionState",
    "ChampionTable",
    "LabConfig",
    "LabResult",
    "LineageNode",
    "SandboxConfig",
    "SandboxError",
    "SandboxLayout",
    "analyze_lineages",
    "materialize_sandbox",
    "run_lab",
    "validate_contained",
]
