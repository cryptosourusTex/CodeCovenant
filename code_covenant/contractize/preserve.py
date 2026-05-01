"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.contractize.preserve             ║
# ║ purpose:      Verify that adding CPC headers to source       ║
# ║               preserves behavior. Compares the AST of the    ║
# ║               original and annotated versions and checks     ║
# ║               that the annotated source still compiles.      ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - original_source: str                                     ║
# ║   - annotated_source: str                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - bool flags for AST equivalence and compile-ability       ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - ast_equivalent must be False if any AST node differs     ║
# ║   - compile_ok must be False on any SyntaxError              ║
# ║   - Must not raise on inputs                                 ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - ast.dump comparison ignores line/column numbers          ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not swallow compile errors silently without signal    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] catch every semantic change                 ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       contractize                                    ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import ast


def ast_equivalent(original_source: str, annotated_source: str) -> bool:
    """Return True if both sources parse to the same AST (ignoring positions)."""
    try:
        original_tree = ast.parse(original_source)
        annotated_tree = ast.parse(annotated_source)
    except SyntaxError:
        return False
    return _normalise(original_tree) == _normalise(annotated_tree)


def compile_ok(source: str, filename: str = "<annotated>") -> tuple[bool, str]:
    """Return (True, '') if source compiles, else (False, error_message)."""
    try:
        compile(source, filename, "exec")
    except SyntaxError as exc:
        return False, f"SyntaxError: {exc}"
    return True, ""


def _normalise(tree: ast.AST) -> str:
    """Dump the AST without line or column offsets for structural comparison."""
    return ast.dump(tree, include_attributes=False, annotate_fields=True)
