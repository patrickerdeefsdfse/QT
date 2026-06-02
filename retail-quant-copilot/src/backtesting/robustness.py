"""Robustness checks for backtest assumptions and execution friction."""

from __future__ import annotations

from copy import deepcopy
from typing import Callable

import pandas as pd
from pydantic import BaseModel, Field

from src.backtesting.schema import BacktestResult
from src.strategy.schema import StrategySpec


class FrictionScenarioRow(BaseModel):
    """One friction scenario result."""

    scenario_name: str
    slippage_rate: float
    transaction_cost: float
    total_friction: float
    total_return: float
    annual_return: float
    max_drawdown: float
    volatility: float
    sharpe_ratio: float
    trade_count: int
    warnings_count: int


class FrictionStressResult(BaseModel):
    """Results from running the same strategy under several friction assumptions."""

    strategy_name: str
    rows: list[FrictionScenarioRow] = Field(default_factory=list)
    backtests: dict[str, BacktestResult] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


BacktestRunner = Callable[[StrategySpec], BacktestResult]


def run_friction_stress(
    strategy: StrategySpec,
    runner: BacktestRunner,
    *,
    slippage_rates: list[float] | None = None,
) -> FrictionStressResult:
    """Run a strategy under multiple slippage assumptions."""
    rates = slippage_rates or [0.0, 0.0005, 0.001, 0.002]
    rows: list[FrictionScenarioRow] = []
    backtests: dict[str, BacktestResult] = {}
    warnings: list[str] = []

    for rate in rates:
        scenario_strategy = deepcopy(strategy)
        scenario_strategy.params = {**scenario_strategy.params, "slippage_rate": rate}
        scenario_name = f"slippage_{rate:.4f}"
        result = runner(scenario_strategy)
        backtests[scenario_name] = result
        metrics = result.metrics
        rows.append(
            FrictionScenarioRow(
                scenario_name=scenario_name,
                slippage_rate=rate,
                transaction_cost=scenario_strategy.transaction_cost,
                total_friction=scenario_strategy.transaction_cost + rate,
                total_return=metrics.total_return,
                annual_return=metrics.annual_return,
                max_drawdown=metrics.max_drawdown,
                volatility=metrics.volatility,
                sharpe_ratio=metrics.sharpe_ratio,
                trade_count=metrics.trade_count or 0,
                warnings_count=len(result.warnings),
            )
        )
        warnings.extend(f"{scenario_name}: {warning}" for warning in result.warnings)

    return FrictionStressResult(
        strategy_name=strategy.strategy_name,
        rows=rows,
        backtests=backtests,
        warnings=warnings,
    )


def friction_rows_to_frame(rows: list[FrictionScenarioRow]) -> pd.DataFrame:
    """Convert friction stress rows to a DataFrame."""
    data = [row.model_dump() if hasattr(row, "model_dump") else row.dict() for row in rows]
    return pd.DataFrame(data)
