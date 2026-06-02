"""Demo market data access helpers."""

from __future__ import annotations

import pandas as pd

from src.data_layer.loaders import load_prices


def get_price_history(symbol: str | None = None) -> pd.DataFrame:
    """Return demo price history, optionally filtered by symbol."""
    prices = load_prices().sort_values(["symbol", "date"])
    if symbol:
        return prices[prices["symbol"] == symbol].reset_index(drop=True)
    return prices.reset_index(drop=True)


def get_latest_prices() -> dict[str, float]:
    """Return latest demo close price by symbol."""
    prices = load_prices().sort_values("date")
    latest = prices.groupby("symbol", as_index=False).tail(1)
    return dict(zip(latest["symbol"], latest["close"]))


def get_industry_map() -> dict[str, str]:
    """Return latest symbol-to-industry mapping from demo prices."""
    prices = load_prices().sort_values("date")
    latest = prices.groupby("symbol", as_index=False).tail(1)
    return dict(zip(latest["symbol"], latest["industry"]))
