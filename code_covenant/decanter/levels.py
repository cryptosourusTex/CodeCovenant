"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.decanter.levels                  ║
# ║ purpose:      Canonical definition of DECANTER hook levels   ║
# ║               0–6 and the policy on where passive vs. action ║
# ║               hooks are safe. Single source of truth; every  ║
# ║               classifier in DECANTER references this module. ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Integer level constants, name + description maps, and    ║
# ║     the policy sets that determine safe insertion            ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Levels must stay within 0–6                              ║
# ║   - Level 0 must remain the prohibited bucket                ║
# ║   - Passive safe set must be a strict subset of all levels   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Level names and descriptions stay in lockstep            ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not move level 0 from "prohibited"                    ║
# ║   - Do not add new levels without updating scanner + docs    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] small, obvious policy surface                  ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       decanter                                       ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

PROHIBITED_LEVEL: int = 0
PURE_LEVEL: int = 1
OBSERVABLE_LEVEL: int = 2
LOCAL_READ_LEVEL: int = 3
NETWORK_READ_LEVEL: int = 4
LOCAL_WRITE_LEVEL: int = 5
EXTERNAL_OR_DESTRUCTIVE_LEVEL: int = 6

ALL_LEVELS: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)

HOOK_LEVEL_NAMES: dict[int, str] = {
    PROHIBITED_LEVEL: "prohibited",
    PURE_LEVEL: "pure",
    OBSERVABLE_LEVEL: "observable",
    LOCAL_READ_LEVEL: "local_read",
    NETWORK_READ_LEVEL: "network_read",
    LOCAL_WRITE_LEVEL: "local_write",
    EXTERNAL_OR_DESTRUCTIVE_LEVEL: "external_or_destructive",
}

HOOK_LEVEL_DESCRIPTIONS: dict[int, str] = {
    PROHIBITED_LEVEL: (
        "Prohibited zone; do not insert any agent hook. Includes auth, "
        "secrets, crypto, and explicitly-forbidden critical-risk code."
    ),
    PURE_LEVEL: (
        "Pure computation with no side effects. Safe for passive and "
        "action hooks."
    ),
    OBSERVABLE_LEVEL: (
        "Already emits observability (logging, metrics). Safe to extend "
        "with additional passive hooks."
    ),
    LOCAL_READ_LEVEL: (
        "Reads local state (filesystem, env vars). Passive hooks safe; "
        "action hooks must be reviewed."
    ),
    NETWORK_READ_LEVEL: (
        "Makes non-mutating network calls. Passive hooks safe; action "
        "hooks must be reviewed."
    ),
    LOCAL_WRITE_LEVEL: (
        "Writes local state (filesystem, DB writes). Passive hooks safe; "
        "action hooks always require review."
    ),
    EXTERNAL_OR_DESTRUCTIVE_LEVEL: (
        "External writes or destructive operations (delete, drop, "
        "rmtree). Every hook requires review."
    ),
}

# Levels where a passive-observation hook (logging / tracing) can be
# proposed without human review. Level 0 is excluded because the zone is
# prohibited. Levels 5 and 6 are excluded because even reading the local
# variables there may expose sensitive data.
PASSIVE_HOOK_SAFE_LEVELS: frozenset[int] = frozenset({1, 2, 3, 4})

# Levels that always require human review before any action hook is
# inserted. DECANTER itself does not propose action hooks in any level.
ACTION_HOOK_REQUIRES_REVIEW: frozenset[int] = frozenset({3, 4, 5, 6})


def level_name(level: int) -> str:
    """Return the canonical name for a hook level integer."""
    return HOOK_LEVEL_NAMES.get(level, "unknown")
