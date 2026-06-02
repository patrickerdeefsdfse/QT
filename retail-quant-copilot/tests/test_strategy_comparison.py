from src.backtesting.comparison import compare_strategies, comparison_rows_to_frame
from src.strategy.parser import parse_strategy_text


def test_compare_strategies_returns_ranked_rows_and_backtests():
    strategies = [
        parse_strategy_text("稳健高股息低波动策略").strategy,
        parse_strategy_text("低估值质量策略").strategy,
        parse_strategy_text("5日均线上穿20日均线的均线趋势策略").strategy,
    ]

    result = compare_strategies(strategies, start_date="2023-04-01", end_date="2024-12-31")

    assert len(result.rows) == 3
    assert len(result.backtests) == 3
    assert result.rows[0].sharpe_ratio >= result.rows[-1].sharpe_ratio
    assert result.warnings


def test_comparison_rows_to_frame_contains_metrics():
    strategies = [
        parse_strategy_text("稳健高股息低波动策略").strategy,
        parse_strategy_text("每月定投1000元ETF").strategy,
    ]
    result = compare_strategies(strategies, start_date="2023-04-01", end_date="2024-12-31")

    frame = comparison_rows_to_frame(result.rows)

    assert {"strategy_name", "total_return", "max_drawdown", "sharpe_ratio"}.issubset(
        frame.columns
    )
    assert len(frame) == 2
