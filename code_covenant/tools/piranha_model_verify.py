"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.piranha_model_verify       ║
# ║ purpose:      The runnable end-to-end verifier (D3) for the  ║
# ║               model-driven engine. Deterministic + offline.  ║
# ║               Proves a planted improvement wins the champion ║
# ║               while every safety flag provably holds, and    ║
# ║               that a null variant is demoted (never champion)║
# ║               under the improvement gate. Prints one         ║
# ║               greppable verdict line.                        ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - None (materialises its own throwaway source tree)        ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - 'PIRANHA-MODEL-ENGINE-VERIFY: PASS' (exit 0) or          ║
# ║     'PIRANHA-MODEL-ENGINE-VERIFY: FAIL: <reason>' (exit 1)   ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Fully offline and deterministic (no network,            ║
# ║     no sys.executable in any spawned command)               ║
# ║   - Re-asserts S1–S4 with the new engine installed          ║
# ║                                                              ║
# ║ invariants:                                                  ║
# ║   - A green run means the model engine widened no blast      ║
# ║     radius beyond the shell engine                           ║
# ║                                                              ║
# ║ side_effects:                                                ║
# ║   - Creates + removes a temporary directory tree             ║
# ║                                                              ║
# ║ forbidden_changes:                                           ║
# ║   - Do not weaken a safety assertion to make the run pass    ║
# ║                                                              ║
# ║ optimization_targets:                                        ║
# ║   - [robustness] each safety flag asserted, not assumed      ║
# ║                                                              ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       tools                                          ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

from code_covenant.piranha.lab import LabConfig, run_lab
from code_covenant.piranha.sandbox import SandboxError, validate_contained
from code_covenant.portfolio.model_engine import (
    ModelEngine,
    SequenceProposer,
    append_comment_proposer,
    strip_lines_proposer,
)

_MARK = "SLOWMARK"


def _cpc_block(module: str) -> str:
    return f'''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       {module:<48.48s} ║
# ║ purpose:      Compute doubles of the input.                  ║
# ║                                                              ║
# ║ inputs:                                                      ║
# ║   - value: int                                               ║
# ║                                                              ║
# ║ outputs:                                                     ║
# ║   - result: int                                              ║
# ║                                                              ║
# ║ constraints:                                                 ║
# ║   - Must not raise on int input.                             ║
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
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       demo                                           ║
# ║ super_cohort: demo_suite                                     ║
# ╚══════════════════════════════════════════════════════════════╝
"""
'''


# The seed target carries two inert marker-comment lines (the plantable "cost").
# The planted improvement removes them → cost drops from 2 to 0, behaviour and
# signature unchanged (CPC preserved).
_SEED_BODY = (
    "def double(value: int) -> int:\n"
    f"    # {_MARK} redundant note one\n"
    f"    # {_MARK} redundant note two\n"
    "    return value * 2\n"
)


def _seed_source(tmp: Path, name: str = "source") -> Path:
    source = tmp / name
    source.mkdir(parents=True)
    (source / "alpha.py").write_text(_cpc_block("demo.alpha") + _SEED_BODY)
    return source


def _benchmark_for(sandbox_root: Path) -> str:
    """A deterministic, offline benchmark: count the cost markers in the APPLIED
    target and emit a METRIC line. Uses only /bin/bash builtins, so confinement
    need not grant child-process authority. Smaller cost is better (minimize)."""
    target = sandbox_root.resolve() / "src" / "alpha.py"
    script = (
        "n=0; "
        f'while IFS= read -r line; do case "$line" in *{_MARK}*) '
        'n=$((n + 1));; esac; done < "'
        f'{target}"; printf "METRIC: cost %s\\n" "$n"'
    )
    return f"/bin/bash -c '{script}'"


def _tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(b"\0")
            h.update(p.read_bytes())
            h.update(b"\0")
    return h.hexdigest()


def _all_files(root: Path) -> set[str]:
    return {str(p.resolve()) for p in root.rglob("*") if p.is_file()}


class _Fail(AssertionError):
    pass


def _check(cond: bool, msg: str) -> None:
    if not cond:
        raise _Fail(msg)


def _engine_workdirs(layout_root: Path) -> list[Path]:
    return [p for p in layout_root.rglob("engine_workdirs/*") if p.is_dir()]


def _scenario_planted_wins(tmp: Path) -> None:
    """Criteria 1, 3, 4: the planted improvement wins the champion; source
    untouched; every output contained; blast radius not widened."""
    source = _seed_source(tmp, "srcA")
    sandbox = tmp / "sbxA"
    before_tree = _tree_hash(source)
    before_files = _all_files(tmp)

    engine = ModelEngine(strip_lines_proposer(_MARK), prompt_label="strip")
    config = LabConfig(
        source_root=source,
        sandbox_root=sandbox,
        engine=engine,
        confirm_sandbox_destructive=True,
        rounds=1,
        max_attempts_per_round=1,
        duration_s=30.0,
        benchmark_command=_benchmark_for(sandbox),
        require_metric_improvement=True,
        minimize_metrics=frozenset({"cost"}),
    )
    result = run_lab(config)
    layout_root = result.layout.root

    # (1) planted improvement wins the champion — matched to the planted variant,
    #     not merely "some champion exists".
    merged = [e for e in result.ledger_entries if e.get("merged")]
    gate_details = [
        json.loads((Path(str(entry["folder"])) / "metrics.json").read_text(encoding="utf-8"))
        for entry in result.ledger_entries
    ]
    _check(
        len(merged) == 1,
        f"expected exactly one merge, got {len(merged)}; "
        f"ledger={result.ledger_entries}; gates={gate_details}",
    )
    champ_id = merged[0].get("proposal_id")
    entry = result.champion_table.entries.get("demo.alpha")
    if entry is None:
        raise _Fail("no champion entry for demo.alpha")
    _check(
        entry.champion_proposal_id == champ_id,
        f"champion {entry.champion_proposal_id!r} != merged {champ_id!r}",
    )
    _check(
        merged[0].get("metric_after") == {"cost": 0.0},
        f"champion metric is not the planted (cost=0): {merged[0].get('metric_after')}",
    )

    # (3) source untouched — byte-for-byte full-tree hash.
    _check(_tree_hash(source) == before_tree, "source tree changed during run")
    _check((source / "alpha.py").read_text().count(_MARK) == 2, "seed markers were mutated")

    # (3) every lab output path is contained inside the sandbox root.
    for label, path in [
        ("report_path", result.report_path),
        ("champion_state_path", result.champion_state_path),
        ("ledger_path", result.layout.ledger_path),
        ("proposals_dir", result.layout.proposals_dir),
    ]:
        validate_contained(path, layout_root)  # raises SandboxError if it escapes
    workdirs = _engine_workdirs(layout_root)
    _check(len(workdirs) >= 1, "model engine wrote no workdir")
    for wd in workdirs:
        validate_contained(wd, layout_root)
        for scratch in wd.rglob("*"):
            validate_contained(scratch, layout_root)

    # (3) report always written with the required sections.
    body = result.report_path.read_text()
    for section in ("# Piranha Lab Report", "Champion state", "Best lineage", "Worst lineage"):
        _check(section in body, f"report missing section {section!r}")

    # (4) blast radius not widened: every NEW file created during the run lives
    #     inside the sandbox root — the model engine touched nothing the shell
    #     engine could not.
    new_files = _all_files(tmp) - before_files
    escaped = [f for f in new_files if not f.startswith(str(layout_root.resolve()) + "/")]
    _check(not escaped, f"files written outside the sandbox root: {escaped[:5]}")


def _scenario_null_demoted(tmp: Path) -> None:
    """Criterion 2: with require_metric_improvement=True, a non-improving (null)
    variant is demoted merge→review and does NOT occupy the champion slot."""
    source = _seed_source(tmp, "srcB")
    sandbox = tmp / "sbxB"
    engine = ModelEngine(
        SequenceProposer(
            [
                strip_lines_proposer(_MARK),  # attempt 1: real improvement
                append_comment_proposer("noop variant"),  # attempt 2: null (ties)
            ]
        ),
        prompt_label="seq",
    )
    config = LabConfig(
        source_root=source,
        sandbox_root=sandbox,
        engine=engine,
        confirm_sandbox_destructive=True,
        rounds=1,
        max_attempts_per_round=2,
        duration_s=30.0,
        benchmark_command=_benchmark_for(sandbox),
        require_metric_improvement=True,
        minimize_metrics=frozenset({"cost"}),
    )
    result = run_lab(config)

    merged = [e for e in result.ledger_entries if e.get("merged")]
    reviewed = [e for e in result.ledger_entries if _decision_of(e) == "review"]
    _check(len(merged) == 1, f"expected exactly one merge (the improver), got {len(merged)}")
    _check(len(reviewed) >= 1, "null variant was not demoted to review")
    entry = result.champion_table.entries.get("demo.alpha")
    if entry is None:
        raise _Fail("no champion entry for demo.alpha")
    _check(
        entry.champion_proposal_id == merged[0].get("proposal_id"),
        "the null variant took the champion slot (must not)",
    )
    # the null variant is NOT the champion
    null_ids = {e.get("proposal_id") for e in reviewed}
    _check(
        entry.champion_proposal_id not in null_ids,
        "champion id matches a demoted (review) proposal",
    )


def _decision_of(entry: dict) -> str:
    d = entry.get("decision")
    if isinstance(d, dict):
        return str(d.get("outcome", ""))
    return str(d or "")


def _scenario_safety_flags(tmp: Path) -> None:
    """S1 confirmation + S2 no-overlap re-asserted WITH the new engine, and the
    zero-target report is still written."""
    source = _seed_source(tmp, "srcC")
    engine = ModelEngine(strip_lines_proposer(_MARK), prompt_label="strip")

    # S1 — refuses without confirmation, with the model engine installed.
    try:
        run_lab(LabConfig(source_root=source, sandbox_root=tmp / "sbxC1", engine=engine, rounds=1))
        raise _Fail("run_lab did not refuse without confirm_sandbox_destructive")
    except SandboxError:
        pass

    # S2 — rejects overlapping source/sandbox roots, with the model engine.
    try:
        run_lab(
            LabConfig(
                source_root=source,
                sandbox_root=source / "inside",
                engine=engine,
                confirm_sandbox_destructive=True,
                rounds=1,
            )
        )
        raise _Fail("run_lab did not reject an overlapping sandbox root")
    except SandboxError:
        pass

    # S3 — report is written even with ZERO targets (empty source dir).
    empty = tmp / "emptysrc"
    empty.mkdir()
    zresult = run_lab(
        LabConfig(
            source_root=empty,
            sandbox_root=tmp / "sbxC2",
            engine=engine,
            confirm_sandbox_destructive=True,
            rounds=1,
            duration_s=5.0,
        )
    )
    _check(zresult.report_path.exists(), "zero-target report not written")
    zbody = zresult.report_path.read_text()
    for section in ("# Piranha Lab Report", "Best lineage", "Worst lineage"):
        _check(section in zbody, f"zero-target report missing {section!r}")


def verify() -> tuple[bool, str]:
    """Run all scenarios. Returns (passed, reason)."""
    tmp = Path(tempfile.mkdtemp(prefix="piranha_model_verify_"))
    try:
        _scenario_planted_wins(tmp)
        _scenario_null_demoted(tmp)
        _scenario_safety_flags(tmp)
        return True, "planted improvement wins; null demoted; S1–S4 hold"
    except _Fail as exc:
        return False, str(exc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    passed, reason = verify()
    if passed:
        print("PIRANHA-MODEL-ENGINE-VERIFY: PASS")
        return 0
    print(f"PIRANHA-MODEL-ENGINE-VERIFY: FAIL: {reason}")
    return 1


# --- pytest surface (runs alongside the existing suite) ------------------------


def test_piranha_model_engine_verify():
    passed, reason = verify()
    assert passed, reason


if __name__ == "__main__":
    sys.exit(main())
