"""Parameter sensitivity analysis for local demo strategies."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from src.backtesting.engine import run_backtest
from src.backtesting.schema import BacktestResult
from src.strategy.schema import FilterRule, StrategySpec


class SensitivityRow(BaseModel):
    """One parameter sensitivity result row."""

    variant_name: str
    strategy_type: str
    params: dict[str, Any]
    total_return: float
    annual_return: float
    max_drawdown: float
    volatility: float
    sharpe_ratio: float
    return_drawdown_ratio: float
    warnings_count: int


class SensitivityResult(BaseModel):
    """Sensitivity analysis result."""

    base_strategy_name: str
    rows: list[SensitivityRow] = Field(default_factory=list)
    backtests: dict[str, BacktestResult] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


def _set_or_add_filter(
    strategy: StrategySpec,
    field: str,
    operator: str,
    value: Any,
    description: str,
) -> None:
    """Update one filter rule in-place or append it when absent."""
    for index, rule in enumerate(strategy.filters):
        if rule.field == field:
            strategy.filters[index] = FilterRule(
                field=field,
                operator=operator,
                value=value,
                description=description,
            )
            return
    strategy.filters.append(
        FilterRule(field=field, operator=operator, value=value, description=description)
    )


def _moving_average_variant(base: StrategySpec, short_ma: int, long_ma: int) -> StrategySpec:
    """Create a moving-average parameter variant."""
    strategy = deepcopy(base)
    strategy.strategy_name = f"{base.strategy_name} {short_ma}/{long_ma}"
    strategy.params = {**strategy.params, "short_ma": short_ma, "long_ma": long_ma}
    strategy.filters = [
        FilterRule(
            field=f"ma_{short_ma}",
            operator=">",
            value=f"ma_{long_ma}",
            description=f"{short_ma} 日均线高于 {long_ma} 日均线。",
        ),
        FilterRule(
            field="close",
            operator=">",
            value=f"ma_{short_ma}",
            description=f"收盘价高于 {short_ma} 日均线。",
        ),
        FilterRule(
            field="volume",
            operator="rank_top",
            value=0.70,
            description="成交量流动性处于前 70%。",
        ),
    ]
    return strategy


def _high_dividend_variant(
    base: StrategySpec,
    min_dividend_yield: float,
    max_volatility_60d: float,
) -> StrategySpec:
    """Create a high-dividend low-volatility parameter variant."""
    strategy = deepcopy(base)
    strategy.strategy_name = (
        f"{base.strategy_name} 股息{min_dividend_yield:.0%}/波动{max_volatility_60d:.0%}"
    )
    strategy.params = {
        **strategy.params,
        "min_dividend_yield": min_dividend_yield,
        "max_volatility_60d": max_volatility_60d,
    }
    _set_or_add_filter(
        strategy,
        "dividend_yield",
        ">=",
        min_dividend_yield,
        f"股息率不低于 {min_dividend_yield:.0%}。",
    )
    _set_or_add_filter(
        strategy,
        "volatility_60d",
        "<=",
        max_volatility_60d,
        f"60 日波动率不高于 {max_volatility_60d:.0%}。",
    )
    return strategy


def _low_valuation_variant(base: StrategySpec, max_pe: float, min_roe: float) -> StrategySpec:
    """Create a low-valuation quality parameter variant."""
    strategy = deepcopy(base)
    strategy.strategy_name = f"{base.strategy_name} PE{max_pe:g}/ROE{min_roe:.0%}"
    strategy.params = {**strategy.params, "max_pe": max_pe, "min_roe": min_roe}
    _set_or_add_filter(strategy, "pe", "<=", max_pe, f"市盈率不高于 {max_pe:g}。")
    _set_or_add_filter(strategy, "roe", ">=", min_roe, f"ROE 不低于 {min_roe:.0%}。")
    return strategy


def _etf_variant(base: StrategySpec, target_holding_count: int) -> StrategySpec:
    """Create an ETF basket-count variant."""
    strategy = deepcopy(base)
    strategy.target_holding_count = target_holding_count
    strategy.strategy_name = f"{base.strategy_name} ETF数{target_holding_count}"
    strategy.params = {**strategy.params, "target_etf_count": target_holding_count}
    return strategy


def build_parameter_variants(strategy: StrategySpec) -> list[StrategySpec]:
    """Build conservative local parameter variants for a StrategySpec."""
    if strategy.strategy_type == "moving_average_trend":
        return [
            _moving_average_variant(strategy, short_ma, long_ma)
            for short_ma, long_ma in [(5, 20), (10, 30), (20, 60), (30, 90)]
        ]
    if strategy.strategy_type == "high_dividend_low_volatility":
        return [
            _high_dividend_variant(strategy, min_yield, max_vol)
            for min_yield in [0.02, 0.03, 0.04]
            for max_vol in [0.20, 0.25, 0.30]
        ]
    if strategy.strategy_type == "low_valuation_quality":
        return [
            _low_valuation_variant(strategy, max_pe, min_roe)
            for max_pe in [10, 15, 20]
            for min_roe in [0.08, 0.10, 0.12]
        ]
    if strategy.strategy_type == "etf_dca":
        return [_etf_variant(strategy, count) for count in [1, 2, 3]]
    return [deepcopy(strategy)]


def _row_from_result(strategy: StrategySpec, result: BacktestResult) -> SensitivityRow:
    """Convert one variant backtest to a sensitivity row."""
    metrics = result.metrics
    ratio = metrics.total_return / metrics.max_drawdown if metrics.max_drawdown > 0 else 0.0
    return SensitivityRow(
        variant_name=strategy.strategy_name,
        strategy_type=strategy.strategy_type,
        params=strategy.params,
        total_return=metrics.total_return,
        annual_return=metrics.annual_return,
        max_drawdown=metrics.max_drawdown,
        volatility=metrics.volatility,
        sharpe_ratio=metrics.sharpe_ratio,
        return_drawdown_ratio=ratio,
        warnings_count=len(result.warnings),
    )


def run_parameter_sensitivity(
    strategy: StrategySpec,
    *,
    start_date: str = "2023-04-01",
    end_date: str = "2024-12-31",
    initial_capital: float = 1.0,
) -> SensitivityResult:
    """Run parameter sensitivity analysis for one strategy."""
    variants = build_parameter_variants(strategy)
    rows: list[SensitivityRow] = []
    backtests: dict[str, BacktestResult] = {}
    warnings: list[str] = []

    for variant in variants:
        result = run_backtest(
            variant,
            start_date=start_date,
            end_date=end_date,
            initial_capital=initial_capital,
        )
        backtests[variant.strategy_name] = result
        rows.append(_row_from_result(variant, result))
        warnings.extend(f"{variant.strategy_name}: {warning}" for warning in result.warnings)

    rows = sorted(rows, key=lambda row: (row.sharpe_ratio, row.total_return), reverse=True)
    return SensitivityResult(
        base_strategy_name=strategy.strategy_name,
        rows=rows,
        backtests=backtests,
        warnings=warnings,
    )


def sensitivity_rows_to_frame(rows: list[SensitivityRow]) -> pd.DataFrame:
    """Convert sensitivity rows to a pandas DataFrame."""
    data = [row.model_dump() if hasattr(row, "model_dump") else row.dict() for row in rows]
    return pd.DataFrame(data)
