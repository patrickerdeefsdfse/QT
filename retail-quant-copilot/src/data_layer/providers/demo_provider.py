"""Local demo data provider."""

from __future__ import annotations

import pandas as pd

from src.data_layer.loaders import load_fundamentals, load_news, load_prices
from src.data_layer.providers.base import DataProvider


class DemoDataProvider(DataProvider):
    """Provider backed by generated local CSV files."""

    name = "demo"

    def prices(self) -> pd.DataFrame:
        """Return local demo price data."""
        return load_prices()

    def fundamentals(self) -> pd.DataFrame:
        """Return local demo fundamental data."""
        return load_fundamentals()

    def news(self) -> pd.DataFrame:
        """Return local demo news data."""
        return load_news()
