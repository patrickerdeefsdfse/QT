"""Basic backtest metric calculations.

These helpers are intentionally small and deterministic so future backtest
engines can rely on code-computed metrics instead of LLM-generated numbers.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _ensure_non_empty(series: pd.Series, name: str) -> pd.Series:
    """Return a numeric series or raise a friendly error for empty input."""
    if series is None or series.empty:
        raise ValueError(f"{name} 不能为空。")
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        raise ValueError(f"{name} 必须包含可计算的数字。")
    return numeric


def calculate_total_return(equity: pd.Series) -> float:
    """Calculate total return from an equity curve."""
    equity = _ensure_non_empty(equity, "净值序列")
    start = float(equity.iloc[0])
    end = float(equity.iloc[-1])
    if start <= 0:
        raise ValueError("净值序列的起始值必须大于 0。")
    return end / start - 1.0


def calculate_annualized_return(equity: pd.Series, trading_days: int = 252) -> float:
    """Calculate annualized return."""
    equity = _ensure_non_empty(equity, "净值序列")
    if trading_days <= 0:
        raise ValueError("trading_days 必须大于 0。")
    start = float(equity.iloc[0])
    end = float(equity.iloc[-1])
    if start <= 0:
        raise ValueError("净值序列的起始值必须大于 0。")
    periods = max(len(equity) - 1, 1)
    return (end / start) ** (trading_days / periods) - 1.0


def calculate_max_drawdown(equity: pd.Series) -> float:
    """Calculate maximum drawdown."""
    equity = _ensure_non_empty(equity, "净值序列")
    if (equity <= 0).any():
        raise ValueError("净值序列必须全部大于 0。")
    drawdown = calculate_drawdown_curve(equity)
    return abs(float(drawdown.min()))


def calculate_drawdown_curve(equity: pd.Series) -> pd.Series:
    """Calculate the drawdown curve from an equity curve."""
    equity = _ensure_non_empty(equity, "净值序列")
    if (equity <= 0).any():
        raise ValueError("净值序列必须全部大于 0。")
    running_max = equity.cummax()
    return equity / running_max - 1.0


def calculate_volatility(returns: pd.Series, trading_days: int = 252) -> float:
    """Calculate annualized volatility."""
    returns = _ensure_non_empty(returns, "收益率序列")
    if trading_days <= 0:
        raise ValueError("trading_days 必须大于 0。")
    if len(returns) <= 1:
        return 0.0
    return float(returns.std(ddof=1) * np.sqrt(trading_days))


def calculate_sharpe_ratio(
    returns: pd.Series,
    risk_free_rate: float = 0.0,
    trading_days: int = 252,
) -> float:
    """Calculate Sharpe ratio."""
    returns = _ensure_non_empty(returns, "收益率序列")
    if trading_days <= 0:
        raise ValueError("trading_days 必须大于 0。")
    if len(returns) <= 1:
        return 0.0
    daily_risk_free = risk_free_rate / trading_days
    excess_returns = returns - daily_risk_free
    volatility = excess_returns.std(ddof=1)
    if volatility == 0 or np.isclose(volatility, 0.0):
        return 0.0
    return float(excess_returns.mean() / volatility * np.sqrt(trading_days))
