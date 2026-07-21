"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.piranha.lab                      ║
# ║ purpose:      Run aggressive, sandbox-only optimization      ║
# ║               rounds. Materialise the sandbox, loop over     ║
# ║               timeboxed portfolio runs inside it, update     ║
# ║               champion state per target, and write the       ║
# ║               piranha_lab_report plus champion state JSON.   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - LabConfig: source, sandbox_root, engine, rounds, budget  ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - LabResult: layout, champion snapshot, lineage report,    ║
# ║     artifact paths                                           ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must refuse to run unless confirm_sandbox_destructive    ║
# ║     is True on the config                                    ║
# ║   - All writes must occur inside sandbox_root                ║
# ║   - Must never modify the original source_root               ║
# ║   - Merge mode is always auto inside the sandbox             ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Champion state is persisted after every round            ║
# ║   - Report is written even when zero targets are found       ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Copies the source into the sandbox                       ║
# ║   - Runs engine subprocesses inside the sandbox              ║
# ║   - Writes ledger, proposals, champion state, and report     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not expose a 'run without confirmation' override      ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] strict sandbox containment                  ║
# ║   - [clarity] one obvious run loop                           ║
# ║                                                              ║
# ║ risk_level:   critical                                       ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       piranha                                        ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from code_covenant.gate.ledger import read_ledger
from code_covenant.piranha.champion import ChampionTable
from code_covenant.piranha.lineage import LineageReport, analyze_lineages
from code_covenant.piranha.sandbox import (
    SandboxConfig,
    SandboxError,
    SandboxLayout,
    materialize_sandbox,
    validate_contained,
)
from code_covenant.portfolio.engines import Engine
from code_covenant.portfolio.runner import PortfolioConfig, run_portfolio
from code_covenant.portfolio.scope import ScopeFilter

from .policy import RISK_ORDER, UtilityPolicy


@dataclass
class LabConfig:
    """All inputs a Piranha Lab run requires."""

    source_root: Path
    sandbox_root: Path
    engine: Engine
    confirm_sandbox_destructive: bool = False
    rounds: int = 3
    duration_s: float = 60.0
    max_attempts_per_round: int | None = None
    scope: ScopeFilter | None = None
    engine_timeout_s: float = 60.0
    gate_timeout_s: float = 60.0
    test_command: str | None = None
    benchmark_command: str | None = None
    allow_repo_root: bool = False
    require_metric_improvement: bool = False
    minimize_metrics: frozenset[str] = field(default_factory=frozenset)
    utility_policy: UtilityPolicy | None = None
    require_process_confinement: bool = True
    allow_engine_network: bool = False


@dataclass
class LabResult:
    """Aggregate record returned by run_lab."""

    layout: SandboxLayout
    champion_table: ChampionTable
    lineage: LineageReport
    rounds_completed: int
    started_at: str
    ended_at: str
    total_attempts: int
    total_merges: int
    report_path: Path
    champion_state_path: Path
    ledger_entries: list[dict[str, Any]] = field(default_factory=list)


def run_lab(config: LabConfig) -> LabResult:
    """Execute every lab round against a freshly-materialised sandbox."""
    if not config.confirm_sandbox_destructive:
        raise SandboxError("Piranha Lab refused to run: set confirm_sandbox_destructive=True")
    if (
        config.utility_policy is not None
        and config.utility_policy.require_tests
        and not config.test_command
    ):
        raise SandboxError("Piranha utility mode requires an immutable --test-command")
    if _effective_confinement(config):
        from code_covenant.piranha.execution import (
            ConfinementError,
            require_confinement_backend,
        )

        try:
            require_confinement_backend()
        except ConfinementError as exc:
            raise SandboxError(str(exc)) from exc
    layout = materialize_sandbox(
        SandboxConfig(
            source_root=config.source_root,
            sandbox_root=config.sandbox_root,
            allow_repo_root=config.allow_repo_root,
        )
    )
    validate_contained(layout.proposals_dir, layout.root)
    validate_contained(layout.ledger_path, layout.root)
    validate_contained(layout.workdir_root, layout.root)
    validate_contained(layout.report_path, layout.root)
    started = _iso_now()
    champions = ChampionTable()
    for round_index in range(1, config.rounds + 1):
        _run_round(config, layout, champions, round_index)
        champions.save(layout.root / "piranha_state.json")
    ended = _iso_now()
    ledger = read_ledger(layout.ledger_path)
    lineage = analyze_lineages(ledger)
    total_attempts = len(ledger)
    total_merges = sum(1 for row in ledger if row.get("merged"))
    report_path = _write_report(
        layout,
        config,
        champions,
        lineage,
        started=started,
        ended=ended,
        total_attempts=total_attempts,
        total_merges=total_merges,
    )
    return LabResult(
        layout=layout,
        champion_table=champions,
        lineage=lineage,
        rounds_completed=config.rounds,
        started_at=started,
        ended_at=ended,
        total_attempts=total_attempts,
        total_merges=total_merges,
        report_path=report_path,
        champion_state_path=layout.root / "piranha_state.json",
        ledger_entries=ledger,
    )


def _run_round(
    config: LabConfig,
    layout: SandboxLayout,
    champions: ChampionTable,
    round_index: int,
) -> None:
    portfolio_config = PortfolioConfig(
        source_root=layout.src,
        output_dir=layout.root / f"round_{round_index:03d}",
        proposals_dir=layout.proposals_dir,
        ledger_path=layout.ledger_path,
        engine=config.engine,
        duration_s=config.duration_s,
        max_attempts=config.max_attempts_per_round,
        merge_mode="auto",
        scope=_effective_scope(config),
        test_command=config.test_command,
        benchmark_command=config.benchmark_command,
        require_metric_improvement=config.require_metric_improvement,
        minimize_metrics=config.minimize_metrics,
        gate_timeout_s=config.gate_timeout_s,
        engine_timeout_s=config.engine_timeout_s,
        benchmark_history_path=layout.benchmark_history_path,
        project_cwd=layout.src,
        utility_policy=config.utility_policy,
        require_process_confinement=_effective_confinement(config),
        allow_engine_network=config.allow_engine_network,
    )
    validate_contained(portfolio_config.output_dir, layout.root)
    result = run_portfolio(portfolio_config)
    for attempt in result.attempts:
        champions.record_attempt(
            module=attempt.target_module,
            proposal_id=attempt.proposal_id,
            decision=attempt.decision,
            proposal_folder=None,
        )


def _write_report(
    layout: SandboxLayout,
    config: LabConfig,
    champions: ChampionTable,
    lineage: LineageReport,
    *,
    started: str,
    ended: str,
    total_attempts: int,
    total_merges: int,
) -> Path:
    summary = champions.summary()
    lines = [
        "# Piranha Lab Report",
        "",
        f"- **Started:** {started}",
        f"- **Ended:**   {ended}",
        f"- **Source:**  `{config.source_root}`",
        f"- **Sandbox:** `{layout.root}`",
        f"- **Rounds:**  {config.rounds}",
        f"- **Attempts:** {total_attempts}",
        f"- **Merges:**  {total_merges}",
        f"- **Utility policy:** {'enabled' if config.utility_policy else 'legacy'}",
        f"- **Utility max risk:** {_utility_policy_value(config, 'max_risk')}",
        f"- **Required utility metrics:** {_required_metrics(config)}",
        f"- **Process confinement:** {_effective_confinement(config)}",
        "",
        "## Champion state",
        f"- targets tracked: {summary.get('targets', 0)}",
        f"- targets with champion: {summary.get('with_champion', 0)}",
        f"- max rejection streak: {summary.get('max_rejection_streak', 0)}",
        "",
        "## Best lineage",
        *_lineage_lines(lineage.best_lineage),
        "",
        "## Worst lineage",
        *_lineage_lines(lineage.worst_lineage),
        "",
        "## Poisoned lineages",
        *_poisoned_lines(lineage.poisoned_lineages),
        "",
        "## Per-target chains",
        *_per_target_lines(lineage.per_target_chains),
        "",
    ]
    layout.report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return layout.report_path


def _lineage_lines(chain: list[str]) -> list[str]:
    if not chain:
        return ["- (none)"]
    return [f"- {proposal_id}" for proposal_id in chain]


def _poisoned_lines(chains: list[list[str]]) -> list[str]:
    if not chains:
        return ["- (none)"]
    return [f"- {' -> '.join(chain)}" for chain in chains]


def _per_target_lines(per_target: dict[str, int]) -> list[str]:
    if not per_target:
        return ["- (none)"]
    return [f"- {module}: {count} root(s)" for module, count in sorted(per_target.items())]


def _iso_now() -> str:
    return datetime.now(UTC).isoformat()


def _effective_confinement(config: LabConfig) -> bool:
    return config.require_process_confinement or bool(
        config.utility_policy and config.utility_policy.require_process_confinement
    )


def _utility_policy_value(config: LabConfig, name: str) -> str:
    if config.utility_policy is None:
        return "n/a"
    return str(getattr(config.utility_policy, name))


def _required_metrics(config: LabConfig) -> str:
    if config.utility_policy is None:
        return "n/a"
    return ", ".join(sorted(config.utility_policy.required_metrics))


def _effective_scope(config: LabConfig) -> ScopeFilter | None:
    if config.utility_policy is None:
        return config.scope
    current = config.scope or ScopeFilter()
    requested_max = current.max_risk
    if requested_max is not None and requested_max not in RISK_ORDER:
        raise SandboxError(f"unknown maximum risk: {requested_max!r}")
    max_risk = config.utility_policy.max_risk
    if requested_max is not None and RISK_ORDER[requested_max] < RISK_ORDER[max_risk]:
        max_risk = requested_max
    return ScopeFilter(
        modules=list(current.modules),
        cohorts=list(current.cohorts),
        super_cohorts=list(current.super_cohorts),
        authorities=list(current.authorities),
        max_risk=max_risk,
        min_risk=current.min_risk,
    )
