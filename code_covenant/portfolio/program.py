"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio.program                ║
# ║ purpose:      Render the instruction program handed to an    ║
# ║               engine for a given CPC. Makes the CPC's        ║
# ║               purpose, constraints, forbidden changes, and   ║
# ║               optimization targets explicit so agents have a ║
# ║               complete briefing.                             ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - cpc: dict                                                ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - str: program text ready to be handed to an engine        ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must never include placeholder tokens from the CPC       ║
# ║   - Must include every forbidden_change                      ║
# ║   - Must state which fields are off-limits                   ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output is deterministic for identical input              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not omit forbidden_changes or constraints             ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] briefing reads like a task description         ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from typing import Any


def program_for_cpc(cpc: dict[str, Any]) -> str:
    """Render a program.md-style briefing for the given CPC."""
    module = cpc.get("module", "unknown")
    purpose = cpc.get("purpose", "")
    lines: list[str] = [
        f"# Program for {module}",
        "",
        "## Purpose",
        purpose or "(no purpose declared)",
        "",
        "## Optimization targets",
        *_bulleted(cpc.get("optimization_targets", [])),
        "",
        "## Constraints you MUST preserve",
        *_bulleted(cpc.get("constraints", [])),
        "",
        "## Invariants that MUST still hold",
        *_bulleted(cpc.get("invariants", [])),
        "",
        "## Forbidden changes",
        *_bulleted(cpc.get("forbidden_changes", [])),
        "",
        "## Inputs",
        *_bulleted(cpc.get("inputs", [])),
        "",
        "## Outputs",
        *_bulleted(cpc.get("outputs", [])),
        "",
        "## Side effects",
        *_bulleted(cpc.get("side_effects", [])),
        "",
        "## Rules",
        "- You may change the implementation only.",
        "- You may NOT modify the CPC header block.",
        "- The function signature must remain stable.",
        "- Every listed constraint must still hold.",
        f"- Risk level is {cpc.get('risk_level', 'unknown')}; act accordingly.",
        "",
        "Return a full replacement file for this module as your proposal.",
    ]
    return "\n".join(lines) + "\n"


def _bulleted(items: list[Any]) -> list[str]:
    if not items:
        return ["- (none)"]
    return [f"- {item}" for item in items]
