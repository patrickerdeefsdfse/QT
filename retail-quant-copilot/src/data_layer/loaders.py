"""Load local demo CSV files with lightweight validation."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from config.settings import DATA_DIR


REQUIRED_COLUMNS = {
    "sample_prices.csv": {
        "date",
        "symbol",
        "close",
        "open",
        "high",
        "low",
        "volume",
        "industry",
        "is_etf",
    },
    "sample_fundamentals.csv": {
        "available_date",
        "period_end",
        "symbol",
        "pe",
        "pb",
        "roe",
        "dividend_yield",
        "net_profit_positive_years",
        "operating_cashflow_positive",
        "asset_liability_ratio",
        "volatility_60d",
        "industry",
    },
    "sample_news.csv": {"date", "symbol", "title", "content", "source", "is_demo"},
    "sample_trades.csv": {"date", "symbol", "side", "quantity", "price", "note", "is_paper"},
}


def _load_csv(filename: str, data_dir: Path | None = None) -> pd.DataFrame:
    """Load a demo CSV and validate its required columns."""
    base_dir = data_dir or DATA_DIR
    path = base_dir / filename
    if not path.exists():
        raise FileNotFoundError(
            f"找不到 {filename}。请先运行：python scripts/generate_sample_data.py"
        )

    frame = pd.read_csv(path)
    missing_columns = REQUIRED_COLUMNS[filename] - set(frame.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"{filename} 缺少必要字段：{missing}")

    date_columns = [column for column in ["date", "available_date", "period_end"] if column in frame.columns]
    for column in date_columns:
        frame[column] = pd.to_datetime(frame[column], errors="coerce")
        if frame[column].isna().any():
            raise ValueError(f"{filename} 包含无法解析的日期字段：{column}。")

    return frame


def load_prices(data_dir: Path | None = None) -> pd.DataFrame:
    """Load demo daily price data."""
    frame = _load_csv("sample_prices.csv", data_dir)
    if (frame["close"] <= 0).any():
        raise ValueError("sample_prices.csv 中存在非正价格。")
    return frame


def load_fundamentals(data_dir: Path | None = None) -> pd.DataFrame:
    """Load demo monthly fundamental data."""
    return _load_csv("sample_fundamentals.csv", data_dir)


def load_news(data_dir: Path | None = None) -> pd.DataFrame:
    """Load demo news data."""
    return _load_csv("sample_news.csv", data_dir)


def load_trades(data_dir: Path | None = None) -> pd.DataFrame:
    """Load demo paper-trading records."""
    return _load_csv("sample_trades.csv", data_dir)
