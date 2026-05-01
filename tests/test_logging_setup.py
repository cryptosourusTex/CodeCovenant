"""Tests for code_covenant.logging_setup."""

from __future__ import annotations

import logging

import pytest

from code_covenant.logging_setup import configure_logging


@pytest.fixture(autouse=True)
def _restore_root_logger():
    root = logging.getLogger()
    original_level = root.level
    original_handlers = list(root.handlers)
    had_marker = getattr(root, "_code_covenant_handler", False)
    yield
    root.setLevel(original_level)
    for extra in [h for h in root.handlers if h not in original_handlers]:
        root.removeHandler(extra)
    if hasattr(root, "_code_covenant_handler") and not had_marker:
        delattr(root, "_code_covenant_handler")


def test_default_level_is_info():
    level = configure_logging()
    assert level == logging.INFO
    assert logging.getLogger().level == logging.INFO


def test_verbose_enables_debug():
    level = configure_logging(verbose=True)
    assert level == logging.DEBUG
    assert logging.getLogger().level == logging.DEBUG


def test_quiet_suppresses_info():
    level = configure_logging(quiet=True)
    assert level == logging.WARNING


def test_quiet_beats_verbose():
    level = configure_logging(verbose=True, quiet=True)
    assert level == logging.WARNING


def test_idempotent_handler_attachment():
    configure_logging()
    handler_count = len(logging.getLogger().handlers)
    configure_logging()
    configure_logging()
    assert len(logging.getLogger().handlers) == handler_count


def test_root_cli_verbose_flag_is_respected(capsys):
    from code_covenant.cli import main

    # --version causes argparse to sys.exit(0) before dispatch, but the
    # parse_known_args pass still processes --verbose; we only need to
    # confirm the flag is accepted (no SystemExit(2)).
    with pytest.raises(SystemExit) as excinfo:
        main(["--verbose", "--version"])
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "code-covenant" in captured.out
