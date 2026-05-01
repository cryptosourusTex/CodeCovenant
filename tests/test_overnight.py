"""Tests for the overnight orchestrator and its CLI."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from code_covenant.overnight import run_overnight
from code_covenant.overnight_config import OvernightConfig, parse_deadline
from code_covenant.overnight_summary import render_summary, to_json
from code_covenant.piranha.sandbox import SandboxError
from code_covenant.tools.overnight import main as overnight_main


# ---------------------------------------------------------------------------
# parse_deadline
# ---------------------------------------------------------------------------


def test_parse_relative_hours():
    now = datetime(2026, 4, 28, 22, 0, tzinfo=UTC)
    deadline = parse_deadline("+6h", now=now)
    assert deadline == now + timedelta(hours=6)


def test_parse_relative_minutes():
    now = datetime(2026, 4, 28, 22, 0, tzinfo=UTC)
    deadline = parse_deadline("+45m", now=now)
    assert deadline == now + timedelta(minutes=45)


def test_parse_relative_seconds():
    now = datetime(2026, 4, 28, 22, 0, tzinfo=UTC)
    deadline = parse_deadline("+30s", now=now)
    assert deadline == now + timedelta(seconds=30)


def test_parse_clock_today_when_in_future():
    now = datetime(2026, 4, 28, 14, 0, tzinfo=UTC)
    deadline = parse_deadline("23:30", now=now)
    assert deadline == now.replace(hour=23, minute=30, second=0, microsecond=0)


def test_parse_clock_rolls_to_tomorrow_when_past():
    now = datetime(2026, 4, 28, 14, 0, tzinfo=UTC)
    deadline = parse_deadline("05:00", now=now)
    expected = now.replace(hour=5, minute=0, second=0, microsecond=0) + timedelta(days=1)
    assert deadline == expected


def test_parse_clock_at_midnight_rolls_forward():
    now = datetime(2026, 4, 28, 14, 0, tzinfo=UTC)
    deadline = parse_deadline("00:00", now=now)
    assert deadline.hour == 0 and deadline.day == 29


def test_parse_rejects_empty_input():
    with pytest.raises(ValueError):
        parse_deadline("")


def test_parse_rejects_bare_number():
    with pytest.raises(ValueError):
        parse_deadline("100")


def test_parse_rejects_unknown_unit():
    with pytest.raises(ValueError):
        parse_deadline("+5d")


def test_parse_rejects_invalid_clock():
    with pytest.raises(ValueError):
        parse_deadline("25:99")


def test_parse_rejects_malformed_relative():
    with pytest.raises(ValueError):
        parse_deadline("+xh")


# ---------------------------------------------------------------------------
# render_summary
# ---------------------------------------------------------------------------


def test_render_summary_includes_required_sections(tmp_path: Path):
    body = render_summary(
        source_root=Path("/repo"),
        sandbox_root=tmp_path,
        deadline=datetime(2026, 4, 29, 5, 0, tzinfo=UTC),
        started=datetime(2026, 4, 28, 22, 0, tzinfo=UTC),
        ended=datetime(2026, 4, 29, 4, 30, tzinfo=UTC),
        engine_kind="shell",
        engine_command="echo hi",
        benchmark_command=None,
        require_metric_improvement=True,
        minimize_metrics=frozenset({"loop_us"}),
        contractize_files=42,
        decanter_count=300,
        attempts=15,
        merges=3,
        recommendation_kind="Harvest",
        recommendation_rationale="merges accumulating",
        analysis_dir=tmp_path / "analysis",
        annotated_dir=tmp_path / "src",
        proposals_dir=tmp_path / "proposals",
        ledger_path=tmp_path / "ledger.jsonl",
        analytics_dir=tmp_path / "analytics",
    )
    for snippet in (
        "Overnight Run Summary",
        "Pre-run analysis",
        "Optimisation",
        "Recommended next run",
        "Where to look",
        "loop_us",
        "Harvest",
    ):
        assert snippet in body, f"missing {snippet!r} in summary"


def test_to_json_round_trips():
    payload = {"a": [1, 2, 3], "b": "x"}
    assert json.loads(to_json(payload)) == payload


# ---------------------------------------------------------------------------
# run_overnight integration
# ---------------------------------------------------------------------------


def _seed_repo(tmp_path: Path) -> Path:
    src = tmp_path / "repo"
    src.mkdir()
    (src / "alpha.py").write_text(
        "def double(value: int) -> int:\n    return value * 2\n"
    )
    (src / "beta.py").write_text(
        "def triple(value: int) -> int:\n    return value + value + value\n"
    )
    return src


def _bench_script(tmp_path: Path) -> Path:
    path = tmp_path / "bench.py"
    path.write_text(
        "import time\n"
        "start = time.perf_counter()\n"
        "total = sum(i * i for i in range(20_000))\n"
        "elapsed_us = (time.perf_counter() - start) * 1_000_000\n"
        "print(f'METRIC: loop_us {elapsed_us:.2f}')\n"
        "print(f'# total={total}')\n"
    )
    return path


def _scripted_engine(tmp_path: Path) -> Path:
    path = tmp_path / "engine.py"
    path.write_text(
        "import argparse, pathlib, shutil\n"
        "p = argparse.ArgumentParser()\n"
        "p.add_argument('--before', required=True)\n"
        "p.add_argument('--after', required=True)\n"
        "a = p.parse_args()\n"
        "shutil.copyfile(a.before, a.after)\n"
    )
    return path


def test_run_overnight_refuses_without_confirm(tmp_path: Path):
    config = OvernightConfig(
        source_root=_seed_repo(tmp_path),
        sandbox_root=tmp_path / "sbx",
        deadline=datetime.now(UTC) + timedelta(seconds=30),
        engine_command="echo hi",
    )
    with pytest.raises(SandboxError):
        run_overnight(config)


def test_run_overnight_refuses_with_empty_engine_command(tmp_path: Path):
    config = OvernightConfig(
        source_root=_seed_repo(tmp_path),
        sandbox_root=tmp_path / "sbx",
        deadline=datetime.now(UTC) + timedelta(seconds=30),
        confirm_destructive=True,
    )
    with pytest.raises(ValueError):
        run_overnight(config)


def test_run_overnight_full_flow_with_short_deadline(tmp_path: Path):
    src = _seed_repo(tmp_path)
    bench = _bench_script(tmp_path)
    engine = _scripted_engine(tmp_path)
    sbx = tmp_path / "sbx"

    config = OvernightConfig(
        source_root=src,
        sandbox_root=sbx,
        deadline=datetime.now(UTC) + timedelta(seconds=8),
        confirm_destructive=True,
        engine_command=f"{sys.executable} {engine} --before {{before}} --after {{after}}",
        benchmark_command=f"{sys.executable} {bench}",
        require_metric_improvement=False,
        minimize_metrics=frozenset({"loop_us"}),
        max_attempts=2,
    )
    result = run_overnight(config)

    # Source repo is byte-identical.
    src_files = sorted(p.name for p in src.glob("*.py"))
    assert src_files == ["alpha.py", "beta.py"]
    for name in src_files:
        assert (src / name).read_text() == _seed_repo_for_check_text(name)

    # Sandbox got everything.
    assert result.sandbox_root.exists()
    assert result.analysis_dir.exists()
    assert (result.analysis_dir / "report.md").exists()
    assert (result.analysis_dir / "decanter").exists()
    assert (result.analysis_dir / "decanter" / "agent_native_map.json").exists()
    assert result.summary_path.exists()
    assert "Overnight Run Summary" in result.summary_path.read_text()

    # Ledger captured at least one attempt.
    assert result.ledger_path.exists()
    entries = [
        json.loads(line)
        for line in result.ledger_path.read_text().splitlines()
        if line.strip()
    ]
    assert len(entries) >= 1
    assert all("metric_after" in e for e in entries)


def _seed_repo_for_check_text(name: str) -> str:
    if name == "alpha.py":
        return "def double(value: int) -> int:\n    return value * 2\n"
    return "def triple(value: int) -> int:\n    return value + value + value\n"


# ---------------------------------------------------------------------------
# CLI integration
# ---------------------------------------------------------------------------


def test_cli_overnight_refuses_without_safety_flag(tmp_path: Path, capsys):
    src = _seed_repo(tmp_path)
    exit_code = overnight_main([
        str(src),
        "--sandbox-root", str(tmp_path / "sbx"),
        "--duration", "+30s",
        "--engine-command", "echo hi",
    ])
    captured = capsys.readouterr()
    assert exit_code == 3
    assert "i-understand-overnight" in captured.err


def test_cli_overnight_rejects_invalid_deadline(tmp_path: Path, capsys):
    src = _seed_repo(tmp_path)
    exit_code = overnight_main([
        str(src),
        "--sandbox-root", str(tmp_path / "sbx"),
        "--i-understand-overnight-modifies-its-sandbox",
        "--duration", "tomorrow",
        "--engine-command", "echo hi",
    ])
    assert exit_code == 2


def test_cli_overnight_runs_with_short_deadline(tmp_path: Path, capsys):
    src = _seed_repo(tmp_path)
    bench = _bench_script(tmp_path)
    engine = _scripted_engine(tmp_path)
    exit_code = overnight_main([
        str(src),
        "--sandbox-root", str(tmp_path / "sbx"),
        "--i-understand-overnight-modifies-its-sandbox",
        "--duration", "+6s",
        "--engine", "shell",
        "--engine-command",
        f"{sys.executable} {engine} --before {{before}} --after {{after}}",
        "--benchmark-command", f"{sys.executable} {bench}",
        "--no-require-improvement",
        "--minimize", "loop_us",
        "--max-attempts", "2",
    ])
    captured = capsys.readouterr()
    assert exit_code == 0, captured.err
    assert "summary:" in captured.out
