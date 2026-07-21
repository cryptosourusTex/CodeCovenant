"""Security and promotion tests for Piranha utility campaigns."""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from code_covenant.gate.ledger import append_ledger_entry
from code_covenant.gate.pipeline import ProposalConfig, evaluate_proposal
from code_covenant.gate.utility import evaluate_static_utility
from code_covenant.piranha.lab import LabConfig, _effective_scope
from code_covenant.piranha.policy import UtilityPolicy
from code_covenant.piranha.utility_engine import UtilityMutationEngine
from code_covenant.portfolio.engines import EngineContext, ScriptedEngine
from code_covenant.portfolio.scope import ScopeFilter
from code_covenant.tools.piranha_utility_verify import verify


_HEADER = '''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       demo.target                                    ║
# ║ purpose:      Return the truth value of an object.           ║
# ║ inputs:                                                      ║
# ║   - value: object                                            ║
# ║ outputs:                                                     ║
# ║   - result: bool                                             ║
# ║ constraints:                                                 ║
# ║   - Preserve Python truthiness semantics.                    ║
# ║ invariants:                                                   ║
# ║   - Public signature is stable.                              ║
# ║ side_effects:                                                 ║
# ║   - None                                                     ║
# ║ forbidden_changes:                                           ║
# ║   - Do not add filesystem, network, or process effects.      ║
# ║ optimization_targets:                                        ║
# ║   - [clarity] reduce incidental control flow                 ║
# ║ risk_level:   low                                            ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       verifier                                       ║
# ║ super_cohort: piranha                                        ║
# ╚══════════════════════════════════════════════════════════════╝
"""

'''


def _before() -> str:
    return (
        _HEADER
        + """def is_ready(value: object) -> bool:
    if value:
        return True
    else:
        return False
"""
    )


def _after(tmp_path: Path) -> str:
    result = UtilityMutationEngine().propose(
        EngineContext(
            target_path=tmp_path / "target.py",
            before_source=_before(),
            cpc={"module": "demo.target"},
            program="reduce control flow",
            workdir=tmp_path / "work",
        )
    )
    assert result.ok, result.error
    assert result.after_source is not None
    return result.after_source


def _before_with_os_import() -> str:
    return _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "import os\n\ndef is_ready(value: object) -> bool:\n",
        1,
    )


def test_static_utility_is_complete_strict_and_non_executing(tmp_path: Path):
    evaluation = evaluate_static_utility(_before(), _after(tmp_path), UtilityPolicy())

    assert evaluation.safe
    assert evaluation.improvement.improved
    assert evaluation.promotable
    assert evaluation.after_metrics["branch_nodes"] < evaluation.before_metrics["branch_nodes"]
    assert evaluation.after_metrics["source_bytes"] < evaluation.before_metrics["source_bytes"]


def test_capability_expansion_is_rejected_before_runtime(tmp_path: Path):
    candidate = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "def is_ready(value: object) -> bool:\n    open('/tmp/piranha-escape', 'w').write('x')\n",
    )

    evaluation = evaluate_static_utility(_before(), candidate, UtilityPolicy())

    assert not evaluation.safe
    assert "filesystem" in evaluation.after_capabilities
    assert any("new code capabilities" in reason for reason in evaluation.safety_reasons)


def test_existing_sensitive_import_does_not_block_legitimate_utility_mutation(
    tmp_path: Path,
):
    before = _before_with_os_import()
    result = UtilityMutationEngine().propose(
        EngineContext(
            target_path=tmp_path / "target.py",
            before_source=before,
            cpc={"module": "demo.target"},
            program="reduce control flow",
            workdir=tmp_path / "work",
        )
    )
    assert result.ok, result.error
    assert result.after_source is not None

    evaluation = evaluate_static_utility(before, result.after_source, UtilityPolicy())

    assert evaluation.safe
    assert evaluation.improvement.improved


def test_existing_os_import_plus_new_exit_is_authority_change():
    before = _before_with_os_import()
    candidate = before.replace(
        "def is_ready(value: object) -> bool:\n",
        "os._exit(0)\n\ndef is_ready(value: object) -> bool:\n",
        1,
    )

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert evaluation.before_capabilities == evaluation.after_capabilities
    assert not evaluation.safe
    assert any(
        "authority-sensitive code changed" in reason and "os._exit" in reason
        for reason in evaluation.safety_reasons
    )


@pytest.mark.parametrize(
    ("setup", "statement", "expected_surface"),
    [
        ("", "eval('1')", "call:eval"),
        ("", "exec('pass')", "call:exec"),
        ("", "compile('1', '<candidate>', 'eval')", "call:compile"),
        ("", "getattr(value, '__class__')", "call:getattr"),
        ("", "setattr(value, 'candidate_flag', True)", "call:setattr"),
        ("", "delattr(value, 'candidate_flag')", "call:delattr"),
        (
            "import signal\n\n",
            "signal.raise_signal(2)",
            "call:signal.raise_signal",
        ),
    ],
)
def test_new_dynamic_or_process_authority_surface_is_rejected(
    setup: str,
    statement: str,
    expected_surface: str,
):
    before = _before().replace("def is_ready", setup + "def is_ready", 1)
    candidate = before.replace(
        "def is_ready(value: object) -> bool:\n",
        f"def is_ready(value: object) -> bool:\n    {statement}\n",
        1,
    )

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert not evaluation.safe
    assert any(expected_surface in reason for reason in evaluation.safety_reasons)


def test_termination_surface_arguments_must_remain_exact():
    before = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "def stop(code: int) -> None:\n"
        "    raise SystemExit(code)\n\n"
        "def is_ready(value: object) -> bool:\n",
        1,
    )
    candidate = before.replace("raise SystemExit(code)", "raise SystemExit(0)", 1)

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert not evaluation.safe
    assert any("raise:SystemExit" in reason for reason in evaluation.safety_reasons)


def test_new_call_into_transitively_terminating_function_is_rejected():
    before = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "import os\n\n"
        "def stop() -> None:\n"
        "    os._exit(0)\n\n"
        "def stop_indirectly() -> None:\n"
        "    stop()\n\n"
        "def is_ready(value: object) -> bool:\n",
        1,
    )
    candidate = before.replace(
        "def is_ready(value: object) -> bool:\n",
        "stop_indirectly()\n\ndef is_ready(value: object) -> bool:\n",
        1,
    )

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert not evaluation.safe
    assert any("call:stop_indirectly" in reason for reason in evaluation.safety_reasons)


def test_aliased_terminating_function_call_is_rejected_even_when_metrics_improve():
    before = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "def stop() -> None:\n"
        "    raise SystemExit(0)\n\n"
        "alias = stop\n\n"
        "def is_ready(value: object) -> bool:\n",
        1,
    )
    candidate = before.replace(
        "def is_ready(value: object) -> bool:\n"
        "    if value:\n"
        "        return True\n"
        "    else:\n"
        "        return False\n",
        "alias()\n\ndef is_ready(value: object) -> bool:\n    return bool(value)\n",
        1,
    )

    evaluation = evaluate_static_utility(
        before,
        candidate,
        UtilityPolicy(required_metrics=frozenset({"source_bytes", "branch_nodes"})),
    )

    assert evaluation.improvement.improved
    assert not evaluation.safe
    assert any("call:stop" in reason for reason in evaluation.safety_reasons)


def test_existing_io_import_does_not_hide_new_low_level_file_write():
    before = _before().replace("def is_ready", "import io\n\ndef is_ready", 1)
    candidate = before.replace(
        "def is_ready(value: object) -> bool:\n"
        "    if value:\n"
        "        return True\n"
        "    else:\n"
        "        return False\n",
        "def is_ready(value: object) -> bool:\n"
        "    if value:\n"
        "        io.FileIO('/tmp/piranha-write', 'w')\n"
        "    return bool(value)\n",
        1,
    )

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert not evaluation.safe
    assert any("io.FileIO" in reason for reason in evaluation.safety_reasons)


def test_dynamic_builtins_lookup_is_authority_sensitive():
    candidate = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "__builtins__['exit']()\n\ndef is_ready(value: object) -> bool:\n",
        1,
    )

    evaluation = evaluate_static_utility(_before(), candidate, UtilityPolicy())

    assert not evaluation.safe
    assert any("dynamic-attribute-subscript" in reason for reason in evaluation.safety_reasons)


def test_lambda_wrapped_termination_makes_the_enclosing_function_immutable():
    before = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "import os\n\n"
        "def maybe_stop(enabled: bool) -> None:\n"
        "    stop = lambda: os._exit(0)\n"
        "    if enabled:\n"
        "        stop()\n\n"
        "def is_ready(value: object) -> bool:\n",
        1,
    )
    candidate = before.replace("    if enabled:\n", "    if True:\n", 1)

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert not evaluation.safe
    assert any(
        "authority-function:maybe_stop" in reason for reason in evaluation.safety_reasons
    )


def test_moving_termination_out_of_its_function_is_rejected():
    before = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "import os\n\n"
        "def dormant_stop() -> None:\n"
        "    os._exit(0)\n\n"
        "def is_ready(value: object) -> bool:\n",
        1,
    )
    candidate = before.replace(
        "def dormant_stop() -> None:\n    os._exit(0)\n",
        "os._exit(0)\n\ndef dormant_stop() -> None:\n    pass\n",
        1,
    )

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert not evaluation.safe
    assert any("authority-function:dormant_stop" in reason for reason in evaluation.safety_reasons)


def test_public_signature_change_is_rejected(tmp_path: Path):
    del tmp_path
    candidate = _before().replace("value: object", "value: object, surprise: bool = False")

    evaluation = evaluate_static_utility(_before(), candidate, UtilityPolicy())

    assert not evaluation.safe
    assert "public API or signature changed" in evaluation.safety_reasons


def test_every_cpc_block_is_preserved_byte_for_byte():
    nested_cpc = """
# ╔════════════════════╗
# ║ CPC: Nested        ║
# ║ purpose: original  ║
# ╚════════════════════╝
"""
    before = _before() + nested_cpc
    candidate = before.replace("purpose: original", "purpose: modified")

    evaluation = evaluate_static_utility(before, candidate, UtilityPolicy())

    assert not evaluation.safe
    assert "one or more CPC block bytes changed" in evaluation.safety_reasons


@pytest.mark.parametrize(
    ("policy_requires_confinement", "config_requires_confinement"),
    [(True, False), (False, True)],
)
def test_pipeline_process_confinement_is_policy_or_config(
    tmp_path: Path,
    monkeypatch,
    policy_requires_confinement: bool,
    config_requires_confinement: bool,
):
    target = tmp_path / "target.py"
    target.write_text(_before(), encoding="utf-8")
    (tmp_path / "test_target.py").write_text(
        "from target import is_ready\nassert is_ready(1) is True\nassert is_ready([]) is False\n",
        encoding="utf-8",
    )
    calls: list[list[str]] = []

    def _fake_confined(argv, *, cwd, timeout_s, policy):
        del policy
        calls.append(list(argv))
        return subprocess.run(  # noqa: S603
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )

    monkeypatch.setattr("code_covenant.piranha.execution.run_confined", _fake_confined)
    result = evaluate_proposal(
        ProposalConfig(
            target_path=target,
            after_source=_after(tmp_path),
            proposals_dir=tmp_path / "proposals",
            ledger_path=tmp_path / "ledger.jsonl",
            cwd=tmp_path,
            test_command=f"{shlex.quote(sys.executable)} test_target.py",
            merge_mode="auto",
            utility_policy=UtilityPolicy(require_process_confinement=policy_requires_confinement),
            require_process_confinement=config_requires_confinement,
        )
    )

    assert result.decision == "merge"
    assert calls
    assert result.ledger_entry["metric_before"]
    assert result.ledger_entry["metric_after"]
    assert result.ledger_entry["utility_evaluation"]["improved"] is True


def test_utility_and_benchmark_ratchets_both_apply_with_separate_cells(
    tmp_path: Path,
    monkeypatch,
):
    target = tmp_path / "target.py"
    target.write_text(_before(), encoding="utf-8")
    (tmp_path / "test_target.py").write_text(
        "from target import is_ready\nassert is_ready(1) is True\n",
        encoding="utf-8",
    )
    ledger = tmp_path / "ledger.jsonl"
    append_ledger_entry(
        ledger,
        {
            "module": "demo.target",
            "merged": True,
            "benchmark_metric_after": {"cost": 1.0},
            "timestamp": "2026-01-01T00:00:00+00:00",
        },
    )
    cells: list[tuple[Path, bool]] = []

    def _fake_confined(argv, *, cwd, timeout_s, policy):
        cells.append((policy.write_root, policy.require_completion_receipt))
        return subprocess.run(  # noqa: S603
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )

    monkeypatch.setattr("code_covenant.piranha.execution.run_confined", _fake_confined)
    result = evaluate_proposal(
        ProposalConfig(
            target_path=target,
            after_source=_after(tmp_path),
            proposals_dir=tmp_path / "proposals",
            ledger_path=ledger,
            cwd=tmp_path,
            test_command=f"{shlex.quote(sys.executable)} test_target.py",
            benchmark_command=(f"{shlex.quote(sys.executable)} -c \"print('METRIC: cost 2')\""),
            merge_mode="auto",
            utility_policy=UtilityPolicy(),
            require_metric_improvement=True,
            minimize_metrics=frozenset({"cost"}),
        )
    )

    assert result.decision == "review"
    assert "benchmark" not in result.reason
    assert "regressed" in result.reason
    assert cells == [
        (result.folder / "runtime" / "tests", True),
        (result.folder / "runtime" / "benchmark", False),
    ]
    assert result.ledger_entry["benchmark_metric_before"] == {"cost": 1.0}
    assert result.ledger_entry["benchmark_metric_after"] == {"cost": 2.0}
    assert result.ledger_entry["utility_evaluation"]["improved"] is True


def test_pipeline_never_executes_capability_expansion(tmp_path: Path, monkeypatch):
    target = tmp_path / "target.py"
    target.write_text(_before(), encoding="utf-8")
    candidate = _before().replace(
        "def is_ready(value: object) -> bool:\n",
        "def is_ready(value: object) -> bool:\n    open('/tmp/piranha-escape', 'w').write('x')\n",
    )
    called = False

    def _must_not_run(*args, **kwargs):
        del args, kwargs
        nonlocal called
        called = True
        raise AssertionError("unsafe candidate reached runtime")

    monkeypatch.setattr("code_covenant.piranha.execution.run_confined", _must_not_run)
    result = evaluate_proposal(
        ProposalConfig(
            target_path=target,
            after_source=candidate,
            proposals_dir=tmp_path / "proposals",
            ledger_path=tmp_path / "ledger.jsonl",
            cwd=tmp_path,
            test_command=f"{shlex.quote(sys.executable)} -c pass",
            merge_mode="auto",
            utility_policy=UtilityPolicy(),
            require_process_confinement=True,
        )
    )

    assert result.decision == "reject"
    assert not called
    assert "new code capabilities" in result.reason


def test_pipeline_rejects_early_interpreter_exit_before_tests(tmp_path: Path, monkeypatch):
    before = _before_with_os_import()
    target = tmp_path / "target.py"
    target.write_text(before, encoding="utf-8")
    candidate = before.replace(
        "def is_ready(value: object) -> bool:\n",
        "os._exit(0)\n\ndef is_ready(value: object) -> bool:\n",
        1,
    )
    called = False

    def _must_not_run(*args, **kwargs):
        del args, kwargs
        nonlocal called
        called = True
        raise AssertionError("termination candidate reached runtime")

    monkeypatch.setattr("code_covenant.piranha.execution.run_confined", _must_not_run)
    result = evaluate_proposal(
        ProposalConfig(
            target_path=target,
            after_source=candidate,
            proposals_dir=tmp_path / "proposals",
            ledger_path=tmp_path / "ledger.jsonl",
            cwd=tmp_path,
            test_command=f"{shlex.quote(sys.executable)} -c pass",
            merge_mode="auto",
            utility_policy=UtilityPolicy(),
        )
    )

    assert result.decision == "reject"
    assert not called
    assert "authority-sensitive code changed" in result.reason
    assert "os._exit" in result.reason


def test_pipeline_never_executes_above_policy_risk(tmp_path: Path, monkeypatch):
    before = _before().replace("risk_level:   low", "risk_level:   medium")
    target = tmp_path / "target.py"
    target.write_text(before, encoding="utf-8")
    candidate_result = UtilityMutationEngine().propose(
        EngineContext(
            target_path=target,
            before_source=before,
            cpc={"module": "demo.target"},
            program="reduce control flow",
            workdir=tmp_path / "work",
        )
    )
    assert candidate_result.ok
    assert candidate_result.after_source is not None
    called = False

    def _must_not_run(*args, **kwargs):
        del args, kwargs
        nonlocal called
        called = True
        raise AssertionError("above-policy candidate reached runtime")

    monkeypatch.setattr("code_covenant.piranha.execution.run_confined", _must_not_run)
    result = evaluate_proposal(
        ProposalConfig(
            target_path=target,
            after_source=candidate_result.after_source,
            proposals_dir=tmp_path / "proposals",
            ledger_path=tmp_path / "ledger.jsonl",
            cwd=tmp_path,
            test_command=f"{shlex.quote(sys.executable)} -c pass",
            merge_mode="auto",
            utility_policy=UtilityPolicy(max_risk="low"),
            require_process_confinement=True,
        )
    )

    assert result.decision == "reject"
    assert not called
    assert "utility risk policy" in result.reason


def test_utility_policy_rejects_unknown_risk_ceiling():
    with pytest.raises(ValueError, match="max_risk"):
        UtilityPolicy(max_risk="mystery")


def test_utility_policy_cannot_reverse_builtin_metric_direction():
    with pytest.raises(ValueError, match="must be minimized"):
        UtilityPolicy(
            required_metrics=frozenset({"source_bytes"}),
            minimize_metrics=frozenset(),
        )


def test_lab_scope_cannot_relax_utility_risk_ceiling(tmp_path: Path):
    config = LabConfig(
        source_root=tmp_path / "source",
        sandbox_root=tmp_path / "sandbox",
        engine=ScriptedEngine(lambda ctx: ctx.before_source),
        scope=ScopeFilter(max_risk="critical"),
        utility_policy=UtilityPolicy(max_risk="medium"),
    )

    assert _effective_scope(config).max_risk == "medium"
    config.scope = ScopeFilter(max_risk="low")
    assert _effective_scope(config).max_risk == "low"


def test_end_to_end_verifier_with_confined_runner_contract(tmp_path: Path, monkeypatch):
    def _fake_confined(argv, *, cwd, timeout_s, policy):
        del policy
        return subprocess.run(  # noqa: S603
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )

    monkeypatch.setattr("code_covenant.piranha.execution.run_confined", _fake_confined)
    monkeypatch.setattr(
        "code_covenant.piranha.execution.require_confinement_backend",
        lambda: None,
    )

    evidence = verify(tmp_path / "verify", check_os_confinement=False)

    assert evidence["useful_proposal"]
    assert evidence["deceptive_proposal"]
