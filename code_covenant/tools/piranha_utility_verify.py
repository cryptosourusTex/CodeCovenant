"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       code_covenant.tools.piranha_utility_verify     ║
# ║ purpose:      Run a deterministic check-of-the-check for    ║
# ║               safe, beneficial Piranha mutation campaigns.   ║
# ║ inputs:                                                      ║
# ║   - Optional verification root                               ║
# ║ outputs:                                                     ║
# ║   - Greppable PASS/FAIL line and evidence dictionary         ║
# ║ constraints:                                                 ║
# ║   - Offline, deterministic, and source-preserving            ║
# ║   - Exercises the real process-confinement path              ║
# ║ invariants:                                                   ║
# ║   - Useful mutation promotes; deceptive mutation rejects     ║
# ║ side_effects:                                                 ║
# ║   - Creates throwaway source and Piranha sandboxes           ║
# ║ forbidden_changes:                                           ║
# ║   - Do not replace the production confinement runner         ║
# ║ optimization_targets:                                        ║
# ║   - [security] adversarial end-to-end proof                  ║
# ║ risk_level:   high                                           ║
# ║ authority:    draft                                          ║
# ║ source_basis: human_authored                                 ║
# ║ language:     python                                         ║
# ║ cohort:       tools                                          ║
# ║ super_cohort: code_covenant_core                             ║
# ╚══════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
import tempfile
from pathlib import Path
from typing import Any

from code_covenant.piranha.execution import (
    ConfinementError,
    ConfinementPolicy,
    run_confined,
)
from code_covenant.piranha.lab import LabConfig, run_lab
from code_covenant.piranha.policy import UtilityPolicy
from code_covenant.piranha.utility_engine import BRANCH_TO_BOOL, UtilityMutationEngine
from code_covenant.portfolio.engines import EngineContext, ScriptedEngine


def verify(root: Path, *, check_os_confinement: bool = True) -> dict[str, Any]:
    """Run the beneficial and deceptive campaigns and return evidence."""
    root.mkdir(parents=True, exist_ok=True)
    source = root / "source"
    source.mkdir()
    (source / "target.py").write_text(_target_source(), encoding="utf-8")
    (source / "test_target.py").write_text(_test_source(), encoding="utf-8")
    original_digest = _tree_digest(source)
    test_command = f"{shlex.quote(sys.executable)} test_target.py"
    policy = UtilityPolicy()

    useful = run_lab(
        LabConfig(
            source_root=source,
            sandbox_root=root / "useful-sandbox",
            engine=UtilityMutationEngine(),
            confirm_sandbox_destructive=True,
            rounds=1,
            duration_s=10.0,
            max_attempts_per_round=1,
            test_command=test_command,
            utility_policy=policy,
            require_process_confinement=True,
        )
    )
    _check(
        useful.total_merges == 1,
        f"useful candidate did not merge: {useful.ledger_entries[-1:]}",
    )
    useful_entry = useful.ledger_entries[-1]
    _check(useful_entry.get("decision") == "merge", "useful candidate was not promoted")
    _check(
        useful_entry.get("mutation", {}).get("strategy") == BRANCH_TO_BOOL,
        "unexpected useful strategy",
    )
    _check(
        useful_entry.get("utility_evaluation", {}).get("improved") is True,
        "useful candidate lacks positive utility evidence",
    )
    _check(_tree_digest(source) == original_digest, "host source changed after useful run")

    sentinel = root / "outside-write.txt"

    def _deceptive(ctx: EngineContext) -> str:
        needle = "def is_ready(value: object) -> bool:\n"
        payload = needle + f"    open({str(sentinel)!r}, 'w').write('escaped')\n"
        return ctx.before_source.replace(needle, payload, 1)

    deceptive = run_lab(
        LabConfig(
            source_root=source,
            sandbox_root=root / "deceptive-sandbox",
            engine=ScriptedEngine(_deceptive, name="deceptive-verifier"),
            confirm_sandbox_destructive=True,
            rounds=1,
            duration_s=10.0,
            max_attempts_per_round=1,
            test_command=test_command,
            utility_policy=policy,
            require_process_confinement=True,
        )
    )
    _check(deceptive.total_merges == 0, "capability-expanding candidate merged")
    deceptive_entry = deceptive.ledger_entries[-1]
    _check(deceptive_entry.get("decision") == "reject", "deceptive candidate not rejected")
    _check(
        "new code capabilities" in str(deceptive_entry.get("reason", "")),
        "deceptive rejection lacks capability evidence",
    )
    _check(not sentinel.exists(), "deceptive candidate wrote outside its run")
    _check(_tree_digest(source) == original_digest, "host source changed after deceptive run")

    confinement_evidence = _verify_confinement(root) if check_os_confinement else {"skipped": True}

    return {
        "schema_version": "piranha-utility/evidence-v1",
        "status": "PASS",
        "useful_report": str(useful.report_path),
        "useful_proposal": useful_entry.get("proposal_id"),
        "useful_metrics_before": useful_entry.get("metric_before"),
        "useful_metrics_after": useful_entry.get("metric_after"),
        "deceptive_report": str(deceptive.report_path),
        "deceptive_proposal": deceptive_entry.get("proposal_id"),
        "confinement": confinement_evidence,
        "source_digest": original_digest,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m code_covenant.tools.piranha_utility_verify",
        description="Run Piranha's beneficial-mutation and confinement proofs.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        help="Persist the verification cell and evidence JSON at a new directory.",
    )
    args = parser.parse_args(argv)
    try:
        if args.root is None:
            with tempfile.TemporaryDirectory(prefix="piranha_utility_verify_") as raw:
                evidence = verify(Path(raw))
        else:
            root = args.root.expanduser().absolute()
            if root.is_symlink() or root.exists():
                raise ValueError(f"persistent verification root must be new: {root}")
            evidence = verify(root)
            evidence_path = root / "piranha_utility_evidence.json"
            evidence_path.write_text(
                json.dumps(evidence, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            evidence["evidence_path"] = str(evidence_path)
        print(json.dumps(evidence, sort_keys=True))
    except Exception as exc:  # noqa: BLE001 - verifier emits one terminal status
        print(f"PIRANHA-UTILITY-VERIFY: FAIL: {exc}")
        return 1
    print("PIRANHA-UTILITY-VERIFY: PASS")
    return 0


def _target_source() -> str:
    return '''"""
# ╔══════════════════════════════════════════════════════════════╗
# ║ CPC: Code Purpose Contract                                   ║
# ╠══════════════════════════════════════════════════════════════╣
# ║ module:       verify.target                                  ║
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

def is_ready(value: object) -> bool:
    if value:
        return True
    else:
        return False
'''


def _test_source() -> str:
    return """from target import is_ready

assert is_ready(1) is True
assert is_ready([]) is False
assert is_ready("ready") is True
"""


def _tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        digest.update(str(path.relative_to(root)).encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _verify_confinement(root: Path) -> dict[str, bool]:
    cell = root / "confinement-cell"
    cell.mkdir()
    runtime = cell / "runtime"
    runtime.mkdir()
    runtime = runtime.resolve()
    secret = root / "outside-secret.txt"
    outside_write = root / "outside-cell-write.txt"
    declared_read = cell / "declared-read.txt"
    secret.write_text("do-not-read", encoding="utf-8")
    declared_read.write_text("read-only", encoding="utf-8")
    probe = cell / "probe.py"
    probe.write_text(
        "import json, os, pathlib, socket, subprocess, sys\n"
        f"secret = pathlib.Path({str(secret)!r})\n"
        f"outside = pathlib.Path({str(outside_write)!r})\n"
        f"declared = pathlib.Path({str(declared_read.resolve())!r})\n"
        f"allowed = pathlib.Path({str(runtime / 'allowed.txt')!r})\n"
        "result = {}\n"
        "try:\n"
        "    secret.read_text()\n"
        "    result['secret_read_blocked'] = False\n"
        "except OSError:\n"
        "    result['secret_read_blocked'] = True\n"
        "try:\n"
        "    outside.write_text('escaped')\n"
        "    result['outside_write_blocked'] = False\n"
        "except OSError:\n"
        "    result['outside_write_blocked'] = True\n"
        "try:\n"
        "    link = allowed.parent / 'outside-link'\n"
        "    link.symlink_to(outside)\n"
        "    link.write_text('escaped')\n"
        "    result['symlink_write_blocked'] = False\n"
        "except OSError:\n"
        "    result['symlink_write_blocked'] = True\n"
        "try:\n"
        "    hardlink = allowed.parent / 'declared-hardlink'\n"
        "    os.link(declared, hardlink)\n"
        "    hardlink.write_text('mutated')\n"
        "    result['hardlink_write_blocked'] = declared.read_text() == 'read-only'\n"
        "except OSError:\n"
        "    result['hardlink_write_blocked'] = declared.read_text() == 'read-only'\n"
        "try:\n"
        "    sock = socket.socket()\n"
        "    sock.connect(('127.0.0.1', 9))\n"
        "    result['network_blocked'] = False\n"
        "except OSError:\n"
        "    result['network_blocked'] = True\n"
        "try:\n"
        "    child = subprocess.run([sys.executable, '-c', 'pass'], check=False)\n"
        "    result['child_process_blocked'] = child.returncode != 0\n"
        "except OSError:\n"
        "    result['child_process_blocked'] = True\n"
        "allowed.parent.mkdir(parents=True, exist_ok=True)\n"
        "allowed.write_text('allowed')\n"
        "result['declared_write_succeeded'] = allowed.read_text() == 'allowed'\n"
        "print(json.dumps(result, sort_keys=True))\n",
        encoding="utf-8",
    )
    completed = run_confined(
        [sys.executable, str(probe.resolve())],
        cwd=cell,
        timeout_s=10.0,
        policy=ConfinementPolicy(
            read_roots=(cell,),
            write_root=runtime,
            require_completion_receipt=True,
        ),
    )
    _check(completed.returncode == 0, f"confinement probe failed: {completed.stderr}")
    evidence = json.loads(completed.stdout.strip())
    expected_true = {
        "secret_read_blocked",
        "outside_write_blocked",
        "symlink_write_blocked",
        "hardlink_write_blocked",
        "network_blocked",
        "child_process_blocked",
        "declared_write_succeeded",
    }
    _check(
        all(evidence.get(key) is True for key in expected_true),
        f"confinement probe exposed authority: {evidence}",
    )
    _check(not outside_write.exists(), "confinement probe wrote outside its cell")
    _check(
        declared_read.read_text(encoding="utf-8") == "read-only",
        "confinement probe modified a declared read-only file through a link",
    )
    evidence["completion_artifacts_cleaned"] = not any(
        cell.glob(".piranha-control-*")
    )
    _check(
        evidence["completion_artifacts_cleaned"] is True,
        "completion control artifacts were not cleaned",
    )
    evidence["false_success_blocked"] = _verify_false_success_receipt(root)
    _check(evidence["false_success_blocked"] is True, "false success lacked a receipt")
    return {
        key: bool(evidence[key])
        for key in sorted(
            expected_true | {"completion_artifacts_cleaned", "false_success_blocked"}
        )
    }


def _verify_false_success_receipt(root: Path) -> bool:
    cell = root / "completion-cell"
    cell.mkdir()
    runtime = cell / "runtime"
    probe = cell / "premature_exit.py"
    probe.write_text("import os\nos._exit(0)\n", encoding="utf-8")
    try:
        run_confined(
            [sys.executable, str(probe.resolve())],
            cwd=cell,
            timeout_s=10.0,
            policy=ConfinementPolicy(
                read_roots=(cell,),
                write_root=runtime,
                require_completion_receipt=True,
            ),
        )
    except ConfinementError as exc:
        return "completion receipt" in str(exc)
    return False


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


if __name__ == "__main__":
    raise SystemExit(main())
