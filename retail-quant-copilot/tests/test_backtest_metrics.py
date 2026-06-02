import pandas as pd
import pytest

from src.backtesting.metrics import (
    calculate_drawdown_curve,
    calculate_max_drawdown,
    calculate_sharpe_ratio,
    calculate_total_return,
)


def test_total_return_from_1_to_1_2_is_20_percent():
    equity = pd.Series([1.0, 1.2])

    assert calculate_total_return(equity) == pytest.approx(0.20)


def test_max_drawdown_from_1_to_1_2_to_0_9_is_25_percent():
    equity = pd.Series([1.0, 1.2, 0.9])

    assert calculate_max_drawdown(equity) == pytest.approx(0.25)


def test_drawdown_curve_tracks_each_point():
    equity = pd.Series([1.0, 1.2, 0.9])

    curve = calculate_drawdown_curve(equity)

    assert curve.iloc[0] == pytest.approx(0.0)
    assert curve.iloc[1] == pytest.approx(0.0)
    assert curve.iloc[2] == pytest.approx(-0.25)


def test_zero_returns_sharpe_does_not_crash():
    returns = pd.Series([0.0, 0.0, 0.0])

    assert calculate_sharpe_ratio(returns) == 0.0


def test_empty_equity_raises_friendly_error():
    with pytest.raises(ValueError, match="不能为空"):
        calculate_total_return(pd.Series(dtype=float))
