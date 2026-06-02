"""Backtest helpers for external price-only research data."""

from __future__ import annotations

import pandas as pd

from src.backtesting.engine import run_backtest
from src.backtesting.schema import BacktestResult
from src.data_layer.quality import validate_price_frame
from src.strategy.schema import StrategySpec


EMPTY_FUNDAMENTAL_COLUMNS = [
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
]


def to_backtest_price_frame(
    frame: pd.DataFrame,
    *,
    default_industry: str = "Unknown",
    is_etf: bool = False,
) -> pd.DataFrame:
    """Convert normalized external prices into the backtest price contract."""
    issues = validate_price_frame(frame)
    if issues:
        raise ValueError(f"外部价格数据质量检查失败：{'; '.join(issues)}")

    price_frame = frame.copy()
    price_frame["date"] = pd.to_datetime(price_frame["date"], errors="coerce")
    price_frame["symbol"] = price_frame["symbol"].astype(str).str.zfill(6)
    price_frame["industry"] = price_frame.get("industry", default_industry)
    price_frame["is_etf"] = bool(is_etf)
    required = ["date", "symbol", "open", "high", "low", "close", "volume", "industry", "is_etf"]
    for column in ["open", "high", "low", "close", "volume"]:
        price_frame[column] = pd.to_numeric(price_frame[column], errors="coerce")
    return price_frame[required].dropna(subset=["date", "symbol", "close"]).copy()


def empty_fundamentals() -> pd.DataFrame:
    """Return an empty fundamental frame compatible with run_backtest."""
    return pd.DataFrame(columns=EMPTY_FUNDAMENTAL_COLUMNS)


def run_price_only_backtest(
    strategy: StrategySpec,
    prices: pd.DataFrame,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    initial_capital: float = 1.0,
) -> BacktestResult:
    """Run a technical price-only strategy on external market data."""
    if strategy.strategy_type != "moving_average_trend":
        raise ValueError("外部价格型回测当前只支持均线趋势等不依赖基本面的策略。")

    price_frame = to_backtest_price_frame(prices)
    result = run_backtest(
        strategy,
        start_date=start_date,
        end_date=end_date,
        initial_capital=initial_capital,
        prices=price_frame,
        fundamentals=empty_fundamentals(),
    )
    result.warnings.append(
        "本次回测使用外部 A 股价格数据，只覆盖价格/成交量规则，不包含基本面、停牌、涨跌停和真实滑点。"
    )
    result.assumptions.append("外部价格型回测仅用于研究，不构成证券投资建议。")
    return result
