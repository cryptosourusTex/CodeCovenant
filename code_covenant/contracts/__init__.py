"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contracts                        ║
# ║ purpose:      Subpackage grouping the CPC data model,        ║
# ║               parser, formatter, and validator. Re-exports   ║
# ║               the public API used by the tools layer.        ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Cpc, parse_first_cpc, format_cpc_python, validate_cpc    ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must keep the public surface small and stable            ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - All re-exports come from sibling modules                 ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not re-export private helpers                         ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the surface narrow                        ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contracts                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.contracts.formatter import format_cpc_python, format_cpc_typescript
from code_covenant.contracts.model import Cpc
from code_covenant.contracts.parser import find_cpc_blocks, parse_cpc_block, parse_first_cpc
from code_covenant.contracts.validator import ValidationIssue, validate_cpc

__all__ = [
    "Cpc",
    "ValidationIssue",
    "find_cpc_blocks",
    "format_cpc_python",
    "format_cpc_typescript",
    "parse_cpc_block",
    "parse_first_cpc",
    "validate_cpc",
]
