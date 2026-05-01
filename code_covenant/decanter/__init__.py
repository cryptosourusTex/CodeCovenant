"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.decanter                         ║
# ║ purpose:      DECANTER subpackage. Classifies every section  ║
# ║               of a source tree into hook levels 0–6, flags   ║
# ║               prohibited zones, and proposes passive         ║
# ║               observation hooks. Writes agent_native_map     ║
# ║               and a human-readable report.                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (namespace only)                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Re-exports of the DECANTER public API                    ║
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
# ║ cohort:       decanter                                       ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.decanter.levels import (
    HOOK_LEVEL_DESCRIPTIONS,
    HOOK_LEVEL_NAMES,
    PASSIVE_HOOK_SAFE_LEVELS,
    PROHIBITED_LEVEL,
)
from code_covenant.decanter.pipeline import DecanterConfig, DecanterResult, run_decanter
from code_covenant.decanter.scanner import HookCandidate, scan_source
from code_covenant.decanter.zones import ZoneSignals, detect_zone_signals

__all__ = [
    "DecanterConfig",
    "DecanterResult",
    "HOOK_LEVEL_DESCRIPTIONS",
    "HOOK_LEVEL_NAMES",
    "HookCandidate",
    "PASSIVE_HOOK_SAFE_LEVELS",
    "PROHIBITED_LEVEL",
    "ZoneSignals",
    "detect_zone_signals",
    "run_decanter",
    "scan_source",
]
