import pandas as pd

from src.strategy.parser import parse_strategy_text
from src.workflow.signal_scanner import scan_payload_with_strategy, scan_strategy_signals


def test_signal_scanner_finds_moving_average_candidate():
    dates = pd.date_range("2024-01-01", periods=70, freq="D")
    rows = []
    for index, date in enumerate(dates):
        rows.append(
            {
                "date": date,
                "symbol": "AAA",
                "close": 10 + index * 0.1,
                "open": 10 + index * 0.1,
                "high": 10.2 + index * 0.1,
                "low": 9.8 + index * 0.1,
                "volume": 1_000_000 + index,
                "industry": "Tech",
                "is_etf": False,
            }
        )
        rows.append(
            {
                "date": date,
                "symbol": "BBB",
                "close": 20 - index * 0.1,
                "open": 20 - index * 0.1,
                "high": 20.2 - index * 0.1,
                "low": 19.8 - index * 0.1,
                "volume": 100_000 + index,
                "industry": "Tech",
                "is_etf": False,
            }
        )
    prices = pd.DataFrame(rows)
    strategy = parse_strategy_text("5日均线上穿20日均线的趋势策略").strategy

    result = scan_strategy_signals(strategy, prices, as_of_date="2024-03-10")

    assert result.candidates
    assert result.candidates[0].symbol == "AAA"
    assert result.rows[-1].symbol == "BBB"
    assert "候选结果是规则命中清单" in result.assumptions[1]


def test_signal_scanner_uses_available_fundamentals_without_lookahead():
    prices = pd.DataFrame(
        [
            {"date": "2024-03-31", "symbol": "AAA", "close": 10, "volume": 100, "industry": "Finance"},
            {"date": "2024-03-31", "symbol": "BBB", "close": 10, "volume": 100, "industry": "Finance"},
        ]
    )
    fundamentals = pd.DataFrame(
        [
            {
                "available_date": "2024-03-01",
                "period_end": "2023-12-31",
                "symbol": "AAA",
                "pe": 10,
                "pb": 1.2,
                "roe": 0.15,
                "dividend_yield": 0.02,
                "net_profit_positive_years": 4,
                "operating_cashflow_positive": True,
                "asset_liability_ratio": 0.4,
                "volatility_60d": 0.2,
                "industry": "Finance",
            },
            {
                "available_date": "2024-04-15",
                "period_end": "2024-03-31",
                "symbol": "BBB",
                "pe": 8,
                "pb": 1.0,
                "roe": 0.18,
                "dividend_yield": 0.02,
                "net_profit_positive_years": 4,
                "operating_cashflow_positive": True,
                "asset_liability_ratio": 0.4,
                "volatility_60d": 0.2,
                "industry": "Finance",
            },
        ]
    )
    strategy = parse_strategy_text("低估值质量策略").strategy

    result = scan_strategy_signals(
        strategy,
        prices,
        fundamentals=fundamentals,
        as_of_date="2024-03-31",
    )

    assert [row.symbol for row in result.rows] == ["AAA"]
    assert result.candidates[0].symbol == "AAA"
    payload = scan_payload_with_strategy(result, strategy)
    assert payload["scan"]["candidate_count"] == 1

