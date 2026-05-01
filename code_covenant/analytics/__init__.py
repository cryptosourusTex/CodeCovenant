"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.analytics                        ║
# ║ purpose:      Analytics research-loop subpackage. Parses     ║
# ║               benchmark metrics, computes noise-floor and    ║
# ║               Pareto verdicts, recommends the next run, and  ║
# ║               emits the four Phase 11 artifacts from a       ║
# ║               ledger.jsonl.                                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (namespace only)                                    ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - Re-exports of the analytics public API                   ║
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
# ║ cohort:       analytics                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from code_covenant.analytics.metrics import (
    extract_metrics_from_gate_stdout,
    parse_metric_lines,
)
from code_covenant.analytics.noise_floor import (
    NoiseFloorVerdict,
    evaluate_noise_floor,
)
from code_covenant.analytics.pareto import (
    ParetoPoint,
    compute_pareto_frontier,
)
from code_covenant.analytics.pipeline import (
    AnalyticsResult,
    run_analytics,
)
from code_covenant.analytics.recommendations import (
    NextRunRecommendation,
    decide_next_run,
)

__all__ = [
    "AnalyticsResult",
    "NextRunRecommendation",
    "NoiseFloorVerdict",
    "ParetoPoint",
    "compute_pareto_frontier",
    "decide_next_run",
    "evaluate_noise_floor",
    "extract_metrics_from_gate_stdout",
    "parse_metric_lines",
    "run_analytics",
]
