"""Compare multiple local demo strategy backtests."""

from __future__ import annotations

from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from src.backtesting.engine import run_backtest
from src.backtesting.schema import BacktestResult
from src.strategy.schema import StrategySpec


class StrategyComparisonRow(BaseModel):
    """One row in a strategy comparison table."""

    strategy_name: str
    strategy_type: str
    total_return: float
    annual_return: float
    max_drawdown: float
    volatility: float
    sharpe_ratio: float
    win_rate: float
    return_drawdown_ratio: float
    trade_count: int
    warnings_count: int


class StrategyComparisonResult(BaseModel):
    """Comparison result for several strategies."""

    rows: list[StrategyComparisonRow] = Field(default_factory=list)
    backtests: dict[str, BacktestResult] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


def _row_from_result(strategy: StrategySpec, result: BacktestResult) -> StrategyComparisonRow:
    """Build one comparison row from a backtest result."""
    metrics = result.metrics
    drawdown = metrics.max_drawdown
    ratio = metrics.total_return / drawdown if drawdown > 0 else 0.0
    return StrategyComparisonRow(
        strategy_name=strategy.strategy_name,
        strategy_type=strategy.strategy_type,
        total_return=metrics.total_return,
        annual_return=metrics.annual_return,
        max_drawdown=metrics.max_drawdown,
        volatility=metrics.volatility,
        sharpe_ratio=metrics.sharpe_ratio,
        win_rate=metrics.win_rate or 0.0,
        return_drawdown_ratio=ratio,
        trade_count=metrics.trade_count or 0,
        warnings_count=len(result.warnings),
    )


def compare_strategies(
    strategies: list[StrategySpec],
    *,
    start_date: str = "2023-04-01",
    end_date: str = "2024-12-31",
    initial_capital: float = 1.0,
) -> StrategyComparisonResult:
    """Run local demo backtests and summarize multiple strategies."""
    rows: list[StrategyComparisonRow] = []
    backtests: dict[str, BacktestResult] = {}
    warnings: list[str] = []

    seen_names: dict[str, int] = {}
    for strategy in strategies:
        result = run_backtest(
            strategy,
            start_date=start_date,
            end_date=end_date,
            initial_capital=initial_capital,
        )
        base_name = strategy.strategy_name
        seen_names[base_name] = seen_names.get(base_name, 0) + 1
        result_key = base_name if seen_names[base_name] == 1 else f"{base_name} #{seen_names[base_name]}"
        backtests[result_key] = result
        rows.append(_row_from_result(strategy, result))
        warnings.extend(f"{result_key}: {warning}" for warning in result.warnings)

    rows = sorted(rows, key=lambda row: (row.sharpe_ratio, row.total_return), reverse=True)
    return StrategyComparisonResult(rows=rows, backtests=backtests, warnings=warnings)


def comparison_rows_to_frame(rows: list[StrategyComparisonRow]) -> pd.DataFrame:
    """Convert comparison rows to a pandas DataFrame."""
    data: list[dict[str, Any]] = [
        row.model_dump() if hasattr(row, "model_dump") else row.dict()
        for row in rows
    ]
    return pd.DataFrame(data)
