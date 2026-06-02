import pandas as pd

from src.backtesting.engine import _latest_fundamentals, run_backtest
from src.strategy.parser import parse_strategy_text


def test_fundamental_selection_uses_available_date_not_future_period():
    fundamentals = pd.DataFrame(
        [
            {
                "available_date": pd.Timestamp("2023-06-30"),
                "period_end": pd.Timestamp("2023-03-31"),
                "symbol": "AAA",
                "pe": 10,
                "pb": 1,
                "roe": 0.10,
                "dividend_yield": 0.03,
                "net_profit_positive_years": 3,
                "operating_cashflow_positive": True,
                "asset_liability_ratio": 0.40,
                "volatility_60d": 0.20,
                "industry": "Finance",
            },
            {
                "available_date": pd.Timestamp("2023-09-30"),
                "period_end": pd.Timestamp("2023-06-30"),
                "symbol": "AAA",
                "pe": 99,
                "pb": 9,
                "roe": 0.01,
                "dividend_yield": 0.0,
                "net_profit_positive_years": 1,
                "operating_cashflow_positive": False,
                "asset_liability_ratio": 0.90,
                "volatility_60d": 0.50,
                "industry": "Finance",
            },
        ]
    )

    selected = _latest_fundamentals(fundamentals, pd.Timestamp("2023-06-30"))

    assert len(selected) == 1
    assert selected.iloc[0]["pe"] == 10
    assert selected.iloc[0]["available_date"] == pd.Timestamp("2023-06-30")


def test_rebalance_signal_does_not_capture_same_day_return():
    prices = pd.DataFrame(
        [
            {
                "date": "2024-01-01",
                "symbol": "AAA",
                "close": 100.0,
                "open": 100.0,
                "high": 100.0,
                "low": 100.0,
                "volume": 1000,
                "industry": "Tech",
                "is_etf": False,
            },
            {
                "date": "2024-01-01",
                "symbol": "BBB",
                "close": 100.0,
                "open": 100.0,
                "high": 100.0,
                "low": 100.0,
                "volume": 1000,
                "industry": "Tech",
                "is_etf": False,
            },
            {
                "date": "2024-01-02",
                "symbol": "AAA",
                "close": 200.0,
                "open": 100.0,
                "high": 200.0,
                "low": 100.0,
                "volume": 1000,
                "industry": "Tech",
                "is_etf": False,
            },
            {
                "date": "2024-01-02",
                "symbol": "BBB",
                "close": 100.0,
                "open": 100.0,
                "high": 100.0,
                "low": 100.0,
                "volume": 1000,
                "industry": "Tech",
                "is_etf": False,
            },
            {
                "date": "2024-01-03",
                "symbol": "AAA",
                "close": 200.0,
                "open": 200.0,
                "high": 200.0,
                "low": 200.0,
                "volume": 1000,
                "industry": "Tech",
                "is_etf": False,
            },
            {
                "date": "2024-01-03",
                "symbol": "BBB",
                "close": 100.0,
                "open": 100.0,
                "high": 100.0,
                "low": 100.0,
                "volume": 1000,
                "industry": "Tech",
                "is_etf": False,
            },
        ]
    )
    fundamentals = pd.DataFrame(
        [
            {
                "available_date": "2024-01-02",
                "period_end": "2023-12-31",
                "symbol": "AAA",
                "pe": 8,
                "pb": 1.0,
                "roe": 0.15,
                "dividend_yield": 0.03,
                "net_profit_positive_years": 4,
                "operating_cashflow_positive": True,
                "asset_liability_ratio": 0.40,
                "volatility_60d": 0.20,
                "industry": "Tech",
            },
            {
                "available_date": "2024-01-02",
                "period_end": "2023-12-31",
                "symbol": "BBB",
                "pe": 20,
                "pb": 3.0,
                "roe": 0.05,
                "dividend_yield": 0.01,
                "net_profit_positive_years": 1,
                "operating_cashflow_positive": True,
                "asset_liability_ratio": 0.50,
                "volatility_60d": 0.20,
                "industry": "Tech",
            },
        ]
    )
    strategy = parse_strategy_text("低估值质量策略，每天调仓").strategy
    strategy.target_holding_count = 1

    result = run_backtest(
        strategy,
        start_date="2024-01-01",
        end_date="2024-01-03",
        prices=prices,
        fundamentals=fundamentals,
    )

    assert result.equity_curve[1]["daily_return"] == 0.0
    assert result.metrics.total_return < 0.01
    assert result.holdings_history[0]["decision_date"] == "2024-01-02"
