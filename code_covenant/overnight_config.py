"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.overnight_config                 ║
# ║ purpose:      Data shapes and deadline parsing for the       ║
# ║               overnight orchestrator. Kept separate so the   ║
# ║               orchestration file stays under the size budget.║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - Deadline strings (HH:MM or +Nh/+Nm/+Ns)                  ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - OvernightConfig + OvernightResult dataclasses            ║
# ║   - parse_deadline -> datetime                               ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - parse_deadline raises ValueError on unrecognised input   ║
# ║   - Field names must stay stable                             ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Returned datetime is timezone-aware (UTC)                ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not silently coerce malformed deadline strings        ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] one obvious shape file                         ║
# ║                                                              ║
# ║ risk_level:   medium                                         ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       overnight                                      ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path


@dataclass
class OvernightConfig:
    """All inputs for an overnight orchestrator run."""

    source_root: Path
    sandbox_root: Path
    deadline: datetime
    confirm_destructive: bool = False
    super_cohort: str = "overnight_run"
    engine_kind: str = "shell"
    engine_command: str = ""
    benchmark_command: str | None = None
    predictor_llm_command: str | None = None
    predictor_llm_timeout_s: float = 60.0
    require_metric_improvement: bool = True
    minimize_metrics: frozenset[str] = field(default_factory=frozenset)
    max_attempts: int | None = None
    engine_timeout_s: float = 120.0
    gate_timeout_s: float = 120.0
    allow_repo_root: bool = False


@dataclass
class OvernightResult:
    """Aggregate record of an overnight run."""

    sandbox_root: Path
    analysis_dir: Path
    annotated_dir: Path
    ledger_path: Path
    analytics_dir: Path
    summary_path: Path
    started_at: str
    ended_at: str
    duration_s: float
    decanter_candidates: int
    contractize_files: int
    lab_attempts: int
    lab_merges: int
    next_run_kind: str
    next_run_rationale: str


def parse_deadline(spec: str, *, now: datetime | None = None) -> datetime:
    """Parse a deadline spec: HH:MM (today/tomorrow), +Nh/+Nm/+Ns relative."""
    now = now or datetime.now(UTC)
    spec = spec.strip()
    if not spec:
        raise ValueError("deadline spec is empty")
    if spec.startswith("+"):
        return _parse_relative(spec, now)
    if ":" in spec:
        return _parse_clock(spec, now)
    raise ValueError(f"unrecognized deadline format: {spec!r}; use HH:MM or +Nh/m/s")


def _parse_relative(spec: str, now: datetime) -> datetime:
    if len(spec) < 3:
        raise ValueError(f"unrecognized relative deadline: {spec!r}")
    unit = spec[-1].lower()
    try:
        amount = int(spec[1:-1])
    except ValueError as exc:
        raise ValueError(f"unrecognized relative deadline: {spec!r}") from exc
    if unit == "h":
        return now + timedelta(hours=amount)
    if unit == "m":
        return now + timedelta(minutes=amount)
    if unit == "s":
        return now + timedelta(seconds=amount)
    raise ValueError(f"unrecognized time unit in {spec!r}; use h/m/s")


def _parse_clock(spec: str, now: datetime) -> datetime:
    try:
        hour_text, minute_text = spec.split(":", 1)
        hour = int(hour_text)
        minute = int(minute_text)
    except ValueError as exc:
        raise ValueError(f"unrecognized HH:MM deadline: {spec!r}") from exc
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"invalid HH:MM range: {spec!r}")
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target
