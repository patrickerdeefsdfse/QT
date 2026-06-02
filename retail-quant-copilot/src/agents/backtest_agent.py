"""Backtest agent wrapper."""

from __future__ import annotations

from src.backtesting.engine import run_backtest
from src.backtesting.schema import BacktestResult
from src.strategy.parser import parse_strategy_text
from src.strategy.schema import StrategySpec


def backtest_strategy(
    strategy_or_text: StrategySpec | str,
    *,
    start_date: str = "2023-04-01",
    end_date: str = "2024-12-31",
) -> BacktestResult:
    """Run a demo backtest from either a StrategySpec or user text."""
    strategy = (
        parse_strategy_text(strategy_or_text).strategy
        if isinstance(strategy_or_text, str)
        else strategy_or_text
    )
    return run_backtest(strategy, start_date=start_date, end_date=end_date)
