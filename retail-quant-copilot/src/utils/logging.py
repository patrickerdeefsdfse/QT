"""Logging setup for the local MVP."""

from __future__ import annotations

import logging


def get_logger(name: str = "retail_quant_copilot") -> logging.Logger:
    """Return a configured project logger without duplicate handlers."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s - %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
