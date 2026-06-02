"""Walk-forward validation for local research backtests."""

from __future__ import annotations

import math
from typing import Callable, Literal

import pandas as pd
from pydantic import BaseModel, Field

from src.backtesting.schema import BacktestResult
from src.backtesting.sensitivity import build_parameter_variants
from src.strategy.schema import StrategySpec


SelectionMetric = Literal["sharpe_ratio", "total_return", "return_drawdown_ratio"]
WalkForwardRunner = Callable[[StrategySpec, str, str], BacktestResult]


class WalkForwardDateWindow(BaseModel):
    """One train/test date split."""

    window_id: int
    train_start: str
    train_end: str
    test_start: str
    test_end: str
    train_days: int
    test_days: int


class WalkForwardRow(BaseModel):
    """One walk-forward validation row."""

    window_id: int
    train_start: str
    train_end: str
    test_start: str
    test_end: str
    selected_variant_name: str
    selected_params: dict[str, object] = Field(default_factory=dict)
    train_total_return: float
    train_max_drawdown: float
    train_sharpe_ratio: float
    test_total_return: float
    test_annual_return: float
    test_max_drawdown: float
    test_volatility: float
    test_sharpe_ratio: float
    test_trade_count: int
    warnings_count: int


class WalkForwardResult(BaseModel):
    """Result from rolling train/test validation."""

    base_strategy_name: str
    selection_metric: SelectionMetric
    rows: list[WalkForwardRow] = Field(default_factory=list)
    backtests: dict[str, BacktestResult] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


def _normalize_dates(available_dates: pd.Series | pd.DatetimeIndex | list[object]) -> pd.DatetimeIndex:
    """Return sorted unique valid dates."""
    dates = pd.to_datetime(pd.Series(available_dates), errors="coerce").dropna()
    if dates.empty:
        raise ValueError("walk-forward 需要至少一组可用交易日期。")
    return pd.DatetimeIndex(dates).sort_values().unique()


def _date_text(value: pd.Timestamp) -> str:
    """Format a timestamp as a YYYY-MM-DD date string."""
    return value.date().isoformat()


def build_walk_forward_windows(
    available_dates: pd.Series | pd.DatetimeIndex | list[object],
    *,
    train_size: int = 252,
    test_size: int = 63,
    step_size: int | None = None,
) -> list[WalkForwardDateWindow]:
    """Build rolling train/test windows from available trading dates."""
    if train_size < 2:
        raise ValueError("train_size 至少需要 2 个交易日。")
    if test_size < 2:
        raise ValueError("test_size 至少需要 2 个交易日。")
    step = step_size or test_size
    if step < 1:
        raise ValueError("step_size 至少需要 1 个交易日。")

    dates = _normalize_dates(available_dates)
    windows: list[WalkForwardDateWindow] = []
    start = 0
    while start + train_size + test_size <= len(dates):
        train_dates = dates[start : start + train_size]
        test_dates = dates[start + train_size : start + train_size + test_size]
        windows.append(
            WalkForwardDateWindow(
                window_id=len(windows) + 1,
                train_start=_date_text(train_dates[0]),
                train_end=_date_text(train_dates[-1]),
                test_start=_date_text(test_dates[0]),
                test_end=_date_text(test_dates[-1]),
                train_days=len(train_dates),
                test_days=len(test_dates),
            )
        )
        start += step
    return windows


def _metric_score(result: BacktestResult, metric: SelectionMetric) -> float:
    """Return the training score used to choose a variant."""
    if metric == "return_drawdown_ratio":
        drawdown = result.metrics.max_drawdown
        score = result.metrics.total_return / drawdown if drawdown > 0 else 0.0
    else:
        score = float(getattr(result.metrics, metric))
    return score if math.isfinite(score) else float("-inf")


def _select_best_variant(
    variants: list[StrategySpec],
    runner: WalkForwardRunner,
    window: WalkForwardDateWindow,
    selection_metric: SelectionMetric,
) -> tuple[StrategySpec, BacktestResult]:
    """Run all variants on one training window and return the best one."""
    scored: list[tuple[float, float, float, StrategySpec, BacktestResult]] = []
    for variant in variants:
        result = runner(variant, window.train_start, window.train_end)
        scored.append(
            (
                _metric_score(result, selection_metric),
                result.metrics.total_return,
                -result.metrics.max_drawdown,
                variant,
                result,
            )
        )
    scored.sort(key=lambda item: item[:3], reverse=True)
    _, _, _, selected, train_result = scored[0]
    return selected, train_result


def run_walk_forward_validation(
    strategy: StrategySpec,
    runner: WalkForwardRunner,
    available_dates: pd.Series | pd.DatetimeIndex | list[object],
    *,
    train_size: int = 252,
    test_size: int = 63,
    step_size: int | None = None,
    selection_metric: SelectionMetric = "sharpe_ratio",
) -> WalkForwardResult:
    """Select parameters on rolling training windows and test them out of sample."""
    windows = build_walk_forward_windows(
        available_dates,
        train_size=train_size,
        test_size=test_size,
        step_size=step_size,
    )
    if not windows:
        raise ValueError(
            "可用交易日不足以构建 walk-forward 窗口；请扩大日期区间或调小训练/测试窗口。"
        )

    variants = build_parameter_variants(strategy)
    if not variants:
        variants = [strategy]

    rows: list[WalkForwardRow] = []
    backtests: dict[str, BacktestResult] = {}
    warnings: list[str] = [
        "Walk-forward 使用滚动训练/样本外窗口，用于观察参数稳定性，不代表未来收益。"
    ]

    for window in windows:
        selected, train_result = _select_best_variant(
            variants,
            runner,
            window,
            selection_metric,
        )
        test_result = runner(selected, window.test_start, window.test_end)
        result_key = f"window_{window.window_id}_{selected.strategy_name}"
        backtests[result_key] = test_result
        warnings.extend(
            f"window_{window.window_id} train {selected.strategy_name}: {warning}"
            for warning in train_result.warnings
        )
        warnings.extend(
            f"window_{window.window_id} test {selected.strategy_name}: {warning}"
            for warning in test_result.warnings
        )
        rows.append(
            WalkForwardRow(
                window_id=window.window_id,
                train_start=window.train_start,
                train_end=window.train_end,
                test_start=window.test_start,
                test_end=window.test_end,
                selected_variant_name=selected.strategy_name,
                selected_params=dict(selected.params),
                train_total_return=train_result.metrics.total_return,
                train_max_drawdown=train_result.metrics.max_drawdown,
                train_sharpe_ratio=train_result.metrics.sharpe_ratio,
                test_total_return=test_result.metrics.total_return,
                test_annual_return=test_result.metrics.annual_return,
                test_max_drawdown=test_result.metrics.max_drawdown,
                test_volatility=test_result.metrics.volatility,
                test_sharpe_ratio=test_result.metrics.sharpe_ratio,
                test_trade_count=test_result.metrics.trade_count or 0,
                warnings_count=len(train_result.warnings) + len(test_result.warnings),
            )
        )

    negative_windows = sum(row.test_total_return < 0 for row in rows)
    if negative_windows:
        warnings.append(f"{negative_windows} 个样本外窗口收益为负，请警惕参数过拟合或市场状态切换。")

    return WalkForwardResult(
        base_strategy_name=strategy.strategy_name,
        selection_metric=selection_metric,
        rows=rows,
        backtests=backtests,
        warnings=warnings,
    )


def walk_forward_rows_to_frame(rows: list[WalkForwardRow]) -> pd.DataFrame:
    """Convert walk-forward rows to a DataFrame."""
    data = [row.model_dump() if hasattr(row, "model_dump") else row.dict() for row in rows]
    return pd.DataFrame(data)
