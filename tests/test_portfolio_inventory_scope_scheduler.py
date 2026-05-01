"""Unit tests for portfolio.inventory, portfolio.scope, portfolio.scheduler."""

from __future__ import annotations

from pathlib import Path

import pytest

from code_covenant.portfolio.inventory import TargetRecord, load_targets
from code_covenant.portfolio.scheduler import TargetScheduler
from code_covenant.portfolio.scope import ScopeFilter, apply_scope


def _cpc_src(module: str, *, risk: str = "low", cohort: str = "demo",
             super_cohort: str = "demo_super_cohort", authority: str = "draft") -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Demo module.                                   ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise.                                          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - Output deterministic.                                    ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - None                                                     ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not change signature.                                 ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] keep it small                                  ║
# ║                                                              ║
# ║ risk_level:   {risk:<48.48s} ║
# ║ authority:    {authority:<48.48s} ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       {cohort:<48.48s} ║
# ║ super_cohort: {super_cohort:<48.48s} ║
# ╚══════════════════════════════════════════════════════════════╝
"""


def noop(value: int) -> int:
    return value
'''


def _seed_project(tmp_path: Path) -> list[Path]:
    files = []
    for module, risk, cohort in [
        ("pkg.alpha", "low", "core"),
        ("pkg.beta", "high", "core"),
        ("pkg.gamma", "medium", "utils"),
    ]:
        path = tmp_path / f"{module.replace('.', '_')}.py"
        path.write_text(_cpc_src(module, risk=risk, cohort=cohort))
        files.append(path)
    (tmp_path / "no_cpc.py").write_text("def foo():\n    return 1\n")
    return files


def test_load_targets_ignores_files_without_cpc(tmp_path: Path):
    _seed_project(tmp_path)
    targets = load_targets(tmp_path)
    modules = sorted(t.module for t in targets)
    assert modules == ["pkg.alpha", "pkg.beta", "pkg.gamma"]


def test_load_targets_uses_default_excludes(tmp_path: Path):
    _seed_project(tmp_path)
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "cache.py").write_text(_cpc_src("pkg.cache"))
    targets = load_targets(tmp_path)
    assert "pkg.cache" not in {t.module for t in targets}


def test_apply_scope_returns_all_when_empty():
    targets = [_make_record("pkg.a"), _make_record("pkg.b")]
    assert len(apply_scope(targets, None)) == 2
    assert len(apply_scope(targets, ScopeFilter())) == 2


def test_apply_scope_filters_by_module_glob():
    targets = [_make_record("pkg.alpha"), _make_record("pkg.beta"), _make_record("util.x")]
    result = apply_scope(targets, ScopeFilter(modules=["pkg.*"]))
    assert {t.module for t in result} == {"pkg.alpha", "pkg.beta"}


def test_apply_scope_filters_by_cohort():
    targets = [
        _make_record("pkg.a", cohort="core"),
        _make_record("pkg.b", cohort="utils"),
    ]
    result = apply_scope(targets, ScopeFilter(cohorts=["utils"]))
    assert [t.module for t in result] == ["pkg.b"]


def test_apply_scope_filters_by_risk_bounds():
    targets = [
        _make_record("pkg.low", risk="low"),
        _make_record("pkg.med", risk="medium"),
        _make_record("pkg.high", risk="high"),
    ]
    result = apply_scope(targets, ScopeFilter(max_risk="medium"))
    assert [t.module for t in result] == ["pkg.low", "pkg.med"]
    result = apply_scope(targets, ScopeFilter(min_risk="medium"))
    assert [t.module for t in result] == ["pkg.med", "pkg.high"]


def test_scheduler_requires_non_empty_targets():
    with pytest.raises(ValueError):
        TargetScheduler(targets=[])


def test_scheduler_serves_each_target_before_revisiting():
    targets = [_make_record(m) for m in ("pkg.a", "pkg.b", "pkg.c")]
    sched = TargetScheduler(targets=targets)
    seen: list[str] = []
    for i in range(3):
        picked = sched.pick_next()
        sched.mark_attempt(picked, "merge", now=float(i))
        seen.append(picked.module)
    assert sorted(seen) == ["pkg.a", "pkg.b", "pkg.c"]


def test_scheduler_picks_longest_idle_after_first_pass():
    targets = [_make_record(m) for m in ("pkg.a", "pkg.b")]
    sched = TargetScheduler(targets=targets)
    first = sched.pick_next()
    sched.mark_attempt(first, "merge", now=10.0)
    second = sched.pick_next()
    sched.mark_attempt(second, "merge", now=20.0)
    third = sched.pick_next()
    assert third.module == first.module


def test_scheduler_stats_track_decisions():
    targets = [_make_record(m) for m in ("pkg.a", "pkg.b")]
    sched = TargetScheduler(targets=targets)
    sched.mark_attempt(targets[0], "merge", now=1.0)
    sched.mark_attempt(targets[1], "reject", now=2.0)
    stats = sched.stats()
    assert stats["merges"] == 1
    assert stats["rejects"] == 1
    assert stats["attempts"] == 2


def _make_record(
    module: str, *, risk: str = "low", cohort: str = "demo"
) -> TargetRecord:
    return TargetRecord(
        module=module,
        file_path=Path(f"/tmp/{module}.py"),
        cpc={
            "module": module,
            "risk_level": risk,
            "cohort": cohort,
            "super_cohort": "demo_super_cohort",
            "authority": "draft",
        },
    )
