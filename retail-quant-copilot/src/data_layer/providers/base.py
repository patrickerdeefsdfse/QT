"""Base data provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class DataProvider(ABC):
    """Abstract interface for future data providers."""

    name: str

    @abstractmethod
    def prices(self) -> pd.DataFrame:
        """Return price data."""

    @abstractmethod
    def fundamentals(self) -> pd.DataFrame:
        """Return fundamental data."""

    @abstractmethod
    def news(self) -> pd.DataFrame:
        """Return news data."""
