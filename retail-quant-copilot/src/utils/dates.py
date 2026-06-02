"""Date helpers for demo workflows."""

from __future__ import annotations

from datetime import date

import pandas as pd


def parse_date(value: str | date | pd.Timestamp) -> pd.Timestamp:
    """Parse a user or data date into a normalized pandas Timestamp."""
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        raise ValueError(f"无法解析日期：{value}")
    return pd.Timestamp(parsed).normalize()


def ensure_date_order(start_date: str | date, end_date: str | date) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Parse dates and ensure start is not after end."""
    start = parse_date(start_date)
    end = parse_date(end_date)
    if start > end:
        raise ValueError("开始日期不能晚于结束日期。")
    return start, end


def default_backtest_range() -> tuple[str, str]:
    """Return the default demo backtest range used by the UI."""
    return "2023-04-01", "2024-12-31"
