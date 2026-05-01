"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       examples.cpc_good.python_valid_module          ║
# ║ purpose:      Serve as a positive fixture for the CPC        ║
# ║               validator. Every required field is populated   ║
# ║               with a non-placeholder value.                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - doubled: int                                             ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on any int input                          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output is always exactly 2 * value                       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change the function signature                     ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the implementation a single expression    ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       examples                                       ║
# ║ super_cohort: code_covenant_fixtures                         ║
# ╚══════════════════════════════════════════════════════════════╝
"""


def double(value: int) -> int:
    return value * 2
