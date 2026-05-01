"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant                                  ║
# ║ purpose:      Package root for Code Covenant. Exposes the    ║
# ║               package version and no runtime behavior.       ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - __version__: str                                         ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not import any heavy dependencies at package load   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - __version__ follows PEP 440                              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add runtime side effects to package import        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the package root empty                    ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       package_root                                   ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

__version__ = "0.1.0.dev0"
