"""Demo fundamental factor access helpers."""

from __future__ import annotations

import pandas as pd

from src.data_layer.loaders import load_fundamentals
from src.utils.dates import parse_date


def get_fundamentals_history(symbol: str | None = None) -> pd.DataFrame:
    """Return demo fundamental history, optionally filtered by symbol."""
    fundamentals = load_fundamentals().sort_values(["symbol", "available_date"])
    if symbol:
        return fundamentals[fundamentals["symbol"] == symbol].reset_index(drop=True)
    return fundamentals.reset_index(drop=True)


def get_latest_fundamentals_as_of(as_of_date: str) -> pd.DataFrame:
    """Return latest available fundamental row per symbol as of a date."""
    date = parse_date(as_of_date)
    fundamentals = load_fundamentals()
    available = fundamentals[fundamentals["available_date"] <= date]
    if available.empty:
        return pd.DataFrame(columns=fundamentals.columns)
    return (
        available.sort_values("available_date")
        .groupby("symbol", as_index=False)
        .tail(1)
        .reset_index(drop=True)
    )
