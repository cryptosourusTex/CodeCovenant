"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.portfolio                        ║
# ║ purpose:      Timeboxed portfolio runner subpackage. Scans   ║
# ║               a contractized project, schedules targets,     ║
# ║               invokes a pluggable engine for proposals, runs ║
# ║               each through the Stage 3 gate, and emits       ║
# ║               morning brief, failure heatmap, and prompt     ║
# ║               analytics artifacts.                           ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (namespace only)                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Re-exports of the public portfolio API                   ║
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
# ║ cohort:       portfolio                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.portfolio.brief import write_brief_artifacts
from code_covenant.portfolio.engines import (
    Engine,
    EngineContext,
    EngineResult,
    ScriptedEngine,
    ShellEngine,
    make_engine,
)
from code_covenant.portfolio.llm_engines import ClaudeCodeEngine, CodexEngine
from code_covenant.portfolio.inventory import TargetRecord, load_targets
from code_covenant.portfolio.program import program_for_cpc
from code_covenant.portfolio.runner import (
    PortfolioConfig,
    PortfolioResult,
    run_portfolio,
)
from code_covenant.portfolio.scheduler import TargetScheduler
from code_covenant.portfolio.scope import apply_scope, ScopeFilter
from code_covenant.portfolio.taxonomy import classify_outcome

__all__ = [
    "ClaudeCodeEngine",
    "CodexEngine",
    "Engine",
    "EngineContext",
    "EngineResult",
    "PortfolioConfig",
    "PortfolioResult",
    "ScopeFilter",
    "ScriptedEngine",
    "ShellEngine",
    "TargetRecord",
    "TargetScheduler",
    "apply_scope",
    "classify_outcome",
    "load_targets",
    "make_engine",
    "program_for_cpc",
    "run_portfolio",
    "write_brief_artifacts",
]
