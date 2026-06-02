import pytest

from src.backtesting.engine import run_backtest
from src.strategy.parser import parse_strategy_text


def test_run_backtest_returns_equity_curve_and_metrics():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy

    result = run_backtest(strategy, start_date="2023-04-01", end_date="2024-12-31")

    assert result.strategy_name == strategy.strategy_name
    assert len(result.equity_curve) > 100
    assert result.metrics.max_drawdown >= 0
    assert result.metrics.trade_count is not None
    assert result.holdings_history
    assert result.drawdown_curve
    assert result.assumptions
    assert any("历史回测不代表未来收益" in warning for warning in result.warnings)


def test_run_backtest_uses_no_future_fundamentals_before_first_factor_date():
    strategy = parse_strategy_text("低估值质量策略").strategy

    result = run_backtest(strategy, start_date="2023-01-03", end_date="2023-02-10")

    assert result.equity_curve[0]["holding_count"] == 0
    assert any("未选出持仓" in warning for warning in result.warnings)


def test_run_backtest_supports_moving_average_strategy():
    strategy = parse_strategy_text("5日均线上穿20日均线的均线趋势策略").strategy

    result = run_backtest(strategy, start_date="2023-04-01", end_date="2024-12-31")

    assert result.metrics.total_return > -1
    assert result.benchmark_curve
    assert result.holdings_history


def test_run_backtest_supports_etf_dca_proxy():
    strategy = parse_strategy_text("每月定投ETF").strategy

    result = run_backtest(strategy, start_date="2023-02-01", end_date="2024-12-31")

    assert result.holdings_history
    assert result.cash_flows
    assert result.invested_capital and result.invested_capital > 0
    assert result.final_portfolio_value and result.final_portfolio_value > 0
    assert len(result.holdings_history[-1]["holdings"]) == strategy.target_holding_count
    assert any("ETF 定投模板" in warning for warning in result.warnings)
    assert any("现金流" in warning for warning in result.warnings)


def test_run_backtest_rejects_invalid_initial_capital():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy

    with pytest.raises(ValueError, match="initial_capital"):
        run_backtest(strategy, initial_capital=0)
