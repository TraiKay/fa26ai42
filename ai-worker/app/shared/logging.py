"""Shared logging access without import-time global configuration."""

from __future__ import annotations

import logging


def get_logger(name: str) -> logging.Logger:
    """Return a standard-library logger owned by the caller's module."""

    return logging.getLogger(name)
