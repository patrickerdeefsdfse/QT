from src.backtesting.sensitivity import (
    build_parameter_variants,
    run_parameter_sensitivity,
    sensitivity_rows_to_frame,
)
from src.strategy.parser import parse_strategy_text


def test_build_moving_average_variants_uses_different_params():
    strategy = parse_strategy_text("5日均线上穿20日均线的均线趋势策略").strategy

    variants = build_parameter_variants(strategy)

    assert len(variants) == 4
    assert variants[0].params["short_ma"] == 5
    assert variants[-1].params["long_ma"] == 90


def test_run_parameter_sensitivity_returns_rows_and_backtests():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy

    result = run_parameter_sensitivity(strategy, start_date="2023-04-01", end_date="2024-12-31")

    assert len(result.rows) == 9
    assert len(result.backtests) == 9
    assert result.rows[0].sharpe_ratio >= result.rows[-1].sharpe_ratio
    assert result.warnings


def test_sensitivity_rows_to_frame_contains_params_and_metrics():
    strategy = parse_strategy_text("每月定投1000元ETF").strategy
    result = run_parameter_sensitivity(strategy, start_date="2023-04-01", end_date="2024-12-31")

    frame = sensitivity_rows_to_frame(result.rows)

    assert {"variant_name", "params", "total_return", "max_drawdown", "sharpe_ratio"}.issubset(
        frame.columns
    )
    assert len(frame) == 3
