"""Immutable stdlib-only behavior oracle for self-hosted Piranha scope campaigns."""

from __future__ import annotations

from pathlib import Path

from code_covenant.portfolio.inventory import TargetRecord
from code_covenant.portfolio.scope import ScopeFilter, apply_scope


def _target(module: str, risk: str) -> TargetRecord:
    return TargetRecord(
        module=module,
        file_path=Path(f"{module}.py"),
        cpc={
            "module": module,
            "cohort": "portfolio",
            "super_cohort": "code_covenant_core",
            "authority": "draft",
            "risk_level": risk,
        },
    )


def main() -> None:
    low = _target("demo.low", "low")
    medium = _target("demo.medium", "medium")
    unknown = _target("demo.unknown", "unknown")
    targets = [low, medium, unknown]

    assert apply_scope(targets, None) == targets
    assert apply_scope(targets, ScopeFilter(max_risk="low")) == [low]
    assert apply_scope(targets, ScopeFilter(min_risk="medium")) == [medium, unknown]
    assert apply_scope(targets, ScopeFilter(modules=["demo.m*"])) == [medium]
    assert apply_scope(targets, ScopeFilter(cohorts=["different"])) == []
    print("PIRANHA-SCOPE-ORACLE: PASS")


if __name__ == "__main__":
    main()
