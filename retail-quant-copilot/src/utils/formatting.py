"""Formatting helpers for UI, reports, and tests."""

from __future__ import annotations


def format_percent(value: float | None, digits: int = 2) -> str:
    """Format a decimal as a percentage."""
    if value is None:
        value = 0.0
    return f"{value:.{digits}%}"


def format_money(value: float | None, digits: int = 2) -> str:
    """Format a money-like value."""
    if value is None:
        value = 0.0
    return f"{value:,.{digits}f}"


def format_float(value: float | None, digits: int = 2) -> str:
    """Format a float with fixed digits."""
    if value is None:
        value = 0.0
    return f"{value:.{digits}f}"
