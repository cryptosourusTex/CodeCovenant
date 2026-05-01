"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       examples.cpc_bad.wrong_authority               ║
# ║ purpose:      Negative fixture. The authority field holds an ║
# ║               invalid value; the validator must flag it.     ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise                                           ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - result is always value + 1                               ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change signature                                  ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep it small                                  ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    blessed                                        ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       examples                                       ║
# ║ super_cohort: code_covenant_fixtures                         ║
# ╚══════════════════════════════════════════════════════════════╝
"""


def increment(value: int) -> int:
    return value + 1
