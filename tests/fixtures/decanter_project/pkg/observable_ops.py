"""Functions that log; expected hook level 2."""

from __future__ import annotations

import logging

LOG = logging.getLogger(__name__)


def log_and_return(value: int) -> int:
    LOG.info("received %s", value)
    return value
