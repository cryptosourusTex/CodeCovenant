"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.overnight                        ║
# ║ purpose:      Glue orchestrator: sandbox the repo,           ║
# ║               contractize + analyse + run portfolio under    ║
# ║               the improvement ratchet until a deadline.      ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - OvernightConfig                                          ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - OvernightResult + overnight_summary.md                   ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Refuse to run without confirm_destructive=True           ║
# ║   - Never modify source_root                                 ║
# ║   - All artifacts live under sandbox_root                    ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - source_root byte-identical before and after              ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Materialises the sandbox; spawns subprocesses; writes    ║
# ║     ledger / proposals / artifacts                           ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not skip the confirm_destructive guard                ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] thin glue layer                                ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       overnight                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from code_covenant.analytics.pipeline import run_analytics
from code_covenant.contractize.pipeline import (
    ContractizeConfig,
    contractize_path,
)
from code_covenant.decanter.pipeline import DecanterConfig, run_decanter
from code_covenant.overnight_config import (
    OvernightConfig,
    OvernightResult,
    parse_deadline,
)
from code_covenant.overnight_summary import render_summary, to_json
from code_covenant.piranha.sandbox import (
    SandboxConfig,
    SandboxError,
    SandboxLayout,
    materialize_sandbox,
)
from code_covenant.portfolio.engines import make_engine
from code_covenant.portfolio.runner import PortfolioConfig, run_portfolio
from code_covenant.reporting import (
    aggregate_inventory,
    format_aggregate_report,
    scan_source,
)

__all__ = [
    "OvernightConfig",
    "OvernightResult",
    "parse_deadline",
    "run_overnight",
]


def run_overnight(config: OvernightConfig) -> OvernightResult:
    """Run the full sandbox -> analyse -> annotate -> optimise -> report chain."""
    if not config.confirm_destructive:
        raise SandboxError(
            "overnight refused to run: set confirm_destructive=True"
        )
    if not config.engine_command:
        raise ValueError("overnight requires a non-empty engine_command")
    started = datetime.now(UTC)

    layout = materialize_sandbox(
        SandboxConfig(
            source_root=config.source_root,
            sandbox_root=config.sandbox_root,
            allow_repo_root=config.allow_repo_root,
        )
    )

    annotated_dir, contractize_files = _annotate_in_place(layout, config)
    analysis_dir = layout.root / "analysis"
    decanter_count = _run_analysis_pass(layout.src, analysis_dir, config)

    portfolio_result = _run_portfolio_until_deadline(layout, config)
    analytics_dir = layout.root / "analytics"
    analytics_result = run_analytics(
        portfolio_result_ledger(layout),
        analytics_dir,
        minimize_metrics=config.minimize_metrics,
    )

    ended = datetime.now(UTC)
    summary_path = layout.root / "overnight_summary.md"
    summary_path.write_text(
        render_summary(
            source_root=config.source_root,
            sandbox_root=layout.root,
            deadline=config.deadline,
            started=started,
            ended=ended,
            engine_kind=config.engine_kind,
            engine_command=config.engine_command,
            benchmark_command=config.benchmark_command,
            require_metric_improvement=config.require_metric_improvement,
            minimize_metrics=config.minimize_metrics,
            contractize_files=contractize_files,
            decanter_count=decanter_count,
            attempts=len(portfolio_result.attempts),
            merges=sum(1 for a in portfolio_result.attempts if a.decision == "merge"),
            recommendation_kind=analytics_result.recommendation.kind,
            recommendation_rationale=analytics_result.recommendation.rationale,
            analysis_dir=analysis_dir,
            annotated_dir=layout.src,
            proposals_dir=layout.root / "proposals",
            ledger_path=portfolio_result_ledger(layout),
            analytics_dir=analytics_dir,
        ),
        encoding="utf-8",
    )

    return OvernightResult(
        sandbox_root=layout.root,
        analysis_dir=analysis_dir,
        annotated_dir=annotated_dir,
        ledger_path=portfolio_result_ledger(layout),
        analytics_dir=analytics_dir,
        summary_path=summary_path,
        started_at=started.isoformat(),
        ended_at=ended.isoformat(),
        duration_s=(ended - started).total_seconds(),
        decanter_candidates=decanter_count,
        contractize_files=contractize_files,
        lab_attempts=len(portfolio_result.attempts),
        lab_merges=sum(1 for a in portfolio_result.attempts if a.decision == "merge"),
        next_run_kind=analytics_result.recommendation.kind,
        next_run_rationale=analytics_result.recommendation.rationale,
    )


def portfolio_result_ledger(layout: SandboxLayout) -> Path:
    """Canonical ledger location used by the overnight runner."""
    return layout.root / "ledger.jsonl"


def _annotate_in_place(
    layout: SandboxLayout, config: OvernightConfig
) -> tuple[Path, int]:
    """Contractize the sandbox source and replace it with the annotated tree."""
    cx_output = layout.root / "contractize_out"
    contractize_path(
        ContractizeConfig(
            source=layout.src,
            output=cx_output,
            mode="annotate",
            super_cohort=config.super_cohort,
            project_root=layout.src,
        )
    )
    annotated = cx_output / "annotated"
    if annotated.exists():
        shutil.rmtree(layout.src)
        shutil.copytree(annotated, layout.src)
    return annotated, sum(1 for _ in layout.src.rglob("*.py"))


def _run_analysis_pass(
    annotated_src: Path, analysis_dir: Path, config: OvernightConfig
) -> int:
    """Run inventory + report + decanter against the annotated sandbox."""
    analysis_dir.mkdir(parents=True, exist_ok=True)
    scan = scan_source(annotated_src)
    aggregates = aggregate_inventory(scan.targets)
    (analysis_dir / "inventory_aggregate.json").write_text(
        to_json(aggregates), encoding="utf-8"
    )
    (analysis_dir / "report.md").write_text(
        format_aggregate_report(
            scan,
            title=f"overnight pre-run analysis ({config.super_cohort})",
            source_label=str(annotated_src),
        ),
        encoding="utf-8",
    )
    decanter_result = run_decanter(
        DecanterConfig(
            source_root=annotated_src,
            output_dir=analysis_dir / "decanter",
        )
    )
    return len(decanter_result.candidates)


def _run_portfolio_until_deadline(
    layout: SandboxLayout, config: OvernightConfig
) -> Any:
    """Build the PortfolioConfig and run until the deadline."""
    duration_s = max(1.0, (config.deadline - datetime.now(UTC)).total_seconds())
    engine = make_engine(
        config.engine_kind, command_template=config.engine_command
    )
    portfolio_config = PortfolioConfig(
        source_root=layout.src,
        output_dir=layout.root / "portfolio_out",
        proposals_dir=layout.root / "proposals",
        ledger_path=portfolio_result_ledger(layout),
        engine=engine,
        duration_s=duration_s,
        max_attempts=config.max_attempts,
        merge_mode="auto",
        benchmark_command=config.benchmark_command,
        gate_timeout_s=config.gate_timeout_s,
        engine_timeout_s=config.engine_timeout_s,
        require_metric_improvement=config.require_metric_improvement,
        minimize_metrics=config.minimize_metrics,
        benchmark_history_path=layout.benchmark_history_path,
    )
    return run_portfolio(portfolio_config)


