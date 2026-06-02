import pandas as pd
import pytest

from src.backtesting.external import run_price_only_backtest
from src.backtesting.walk_forward import (
    build_walk_forward_windows,
    run_walk_forward_validation,
    walk_forward_rows_to_frame,
)
from src.strategy.parser import parse_strategy_text


def sample_external_prices() -> pd.DataFrame:
    dates = pd.bdate_range("2024-01-02", periods=90)
    rows = []
    for index, date in enumerate(dates):
        for offset, symbol in enumerate(["000001", "600519"]):
            close = 10 + index * (0.04 + offset * 0.01)
            rows.append(
                {
                    "date": date.date().isoformat(),
                    "symbol": symbol,
                    "open": close * 0.99,
                    "high": close * 1.01,
                    "low": close * 0.98,
                    "close": close,
                    "volume": 1000 + index,
                    "amount": 10000 + index,
                    "turnover_rate": 0.5,
                    "market": "A_share",
                    "adjust": "qfq",
                    "source": "akshare.stock_zh_a_hist",
                    "is_real_data": True,
                }
            )
    return pd.DataFrame(rows)


def test_build_walk_forward_windows_uses_rolling_train_test_splits():
    dates = pd.bdate_range("2024-01-02", periods=20)

    windows = build_walk_forward_windows(dates, train_size=8, test_size=4)

    assert len(windows) == 3
    assert windows[0].train_start == "2024-01-02"
    assert windows[0].test_start == "2024-01-12"
    assert windows[1].train_start == "2024-01-08"


def test_run_walk_forward_validation_selects_train_variant_then_tests_out_of_sample():
    prices = sample_external_prices()
    strategy = parse_strategy_text("5日均线上穿20日均线的均线趋势策略").strategy
    strategy.target_holding_count = 2

    result = run_walk_forward_validation(
        strategy,
        lambda variant, start, end: run_price_only_backtest(
            variant,
            prices,
            start_date=start,
            end_date=end,
        ),
        prices["date"],
        train_size=30,
        test_size=10,
    )
    frame = walk_forward_rows_to_frame(result.rows)

    assert result.rows
    assert result.backtests
    assert {"selected_variant_name", "test_total_return", "test_sharpe_ratio"}.issubset(
        frame.columns
    )
    assert result.rows[0].train_end < result.rows[0].test_start
    assert any("Walk-forward" in warning for warning in result.warnings)


def test_run_walk_forward_validation_rejects_too_short_history():
    prices = sample_external_prices().head(10)
    strategy = parse_strategy_text("5日均线上穿20日均线的均线趋势策略").strategy

    with pytest.raises(ValueError, match="可用交易日不足"):
        run_walk_forward_validation(
            strategy,
            lambda variant, start, end: run_price_only_backtest(
                variant,
                prices,
                start_date=start,
                end_date=end,
            ),
            prices["date"],
            train_size=30,
            test_size=10,
        )
