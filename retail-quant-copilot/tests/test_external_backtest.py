import pandas as pd
import pytest

from src.backtesting.external import run_price_only_backtest, to_backtest_price_frame
from src.strategy.parser import parse_strategy_text


def external_prices():
    dates = pd.bdate_range("2024-01-02", periods=80)
    rows = []
    for index, date in enumerate(dates):
        for offset, symbol in enumerate(["000001", "600519"]):
            close = 10 + index * (0.03 + offset * 0.01)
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


def test_to_backtest_price_frame_adds_required_columns():
    frame = to_backtest_price_frame(external_prices())

    assert {"industry", "is_etf", "date", "symbol", "close"}.issubset(frame.columns)
    assert frame["is_etf"].eq(False).all()


def test_run_price_only_backtest_supports_moving_average_strategy():
    strategy = parse_strategy_text("5日均线上穿20日均线的均线趋势策略").strategy
    strategy.target_holding_count = 2

    result = run_price_only_backtest(
        strategy,
        external_prices(),
        start_date="2024-01-02",
        end_date="2024-04-19",
    )

    assert result.equity_curve
    assert result.holdings_history
    assert any("外部 A 股价格数据" in warning for warning in result.warnings)


def test_run_price_only_backtest_rejects_fundamental_strategy():
    strategy = parse_strategy_text("低估值质量策略").strategy

    with pytest.raises(ValueError, match="只支持均线趋势"):
        run_price_only_backtest(strategy, external_prices())
