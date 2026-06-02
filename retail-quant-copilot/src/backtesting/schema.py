"""Pydantic schemas for backtest results."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class BacktestMetrics(BaseModel):
    """Core metrics calculated from an equity curve."""

    total_return: float
    annual_return: float
    max_drawdown: float
    volatility: float
    sharpe_ratio: float
    win_rate: float | None = None
    turnover: float | None = None
    trade_count: int | None = None


class BacktestResult(BaseModel):
    """Result object returned by the local backtest engine."""

    strategy_name: str
    start_date: str
    end_date: str
    metrics: BacktestMetrics
    benchmark_metrics: BacktestMetrics | None = None
    excess_total_return: float | None = None
    equity_curve: list[dict[str, Any]]
    drawdown_curve: list[dict[str, Any]] = Field(default_factory=list)
    benchmark_curve: list[dict[str, Any]] | None = None
    holdings_history: list[dict[str, Any]] = Field(default_factory=list)
    cash_flows: list[dict[str, Any]] = Field(default_factory=list)
    invested_capital: float | None = None
    final_portfolio_value: float | None = None
    warnings: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


def backtest_result_to_dict(result: BacktestResult) -> dict[str, Any]:
    """Return a dict for Pydantic v1 and v2 result models."""
    return result.model_dump() if hasattr(result, "model_dump") else result.dict()
