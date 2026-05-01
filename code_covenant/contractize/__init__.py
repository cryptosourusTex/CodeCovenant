"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize                      ║
# ║ purpose:      Subpackage that walks a Python project, emits  ║
# ║               draft CPCs for every discrete section, and     ║
# ║               either annotates the source in place or writes ║
# ║               an external inventory file.                    ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (namespace only)                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Re-exports of pipeline, analyzer, drafter, injector      ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must keep the public API narrow and intentional          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Re-exports originate from sibling modules only           ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not expose private helpers through the package root   ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep the surface minimal                       ║
# ║                                                              ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contractize                                    ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.contractize.analyzer import analyze_file, analyze_source
from code_covenant.contractize.drafter import draft_cpc_for_section, draft_file_cpc
from code_covenant.contractize.injector import inject_cpcs_into_source
from code_covenant.contractize.pipeline import ContractizeConfig, contractize_path
from code_covenant.contractize.preserve import ast_equivalent, compile_ok
from code_covenant.contractize.sections import CodeSection, FileAnalysis

__all__ = [
    "CodeSection",
    "ContractizeConfig",
    "FileAnalysis",
    "analyze_file",
    "analyze_source",
    "ast_equivalent",
    "compile_ok",
    "contractize_path",
    "draft_cpc_for_section",
    "draft_file_cpc",
    "inject_cpcs_into_source",
]
