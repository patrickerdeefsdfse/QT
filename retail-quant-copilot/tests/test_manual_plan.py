import pytest

from src.backtesting.engine import run_backtest
from src.execution.manual_plan import build_manual_review_plan, manual_plan_to_markdown
from src.execution.policy import LiveTradingNotAllowed, validate_execution_mode
from src.risk.diagnostics import diagnose_strategy_risk
from src.strategy.parser import parse_strategy_text


def test_manual_review_plan_uses_latest_backtest_holdings():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy
    result = run_backtest(strategy, start_date="2023-04-01", end_date="2024-12-31")
    diagnostics = diagnose_strategy_risk(strategy, result)

    plan = build_manual_review_plan(strategy, backtest=result, diagnostics=diagnostics)
    markdown = manual_plan_to_markdown(plan)

    assert plan.mode == "manual_review_plan"
    assert plan.items
    assert any(item.action == "review_holding" for item in plan.items)
    assert "自动实盘下单" in plan.blocked_actions
    assert "不会连接券商" in markdown


def test_manual_review_plan_waits_when_no_backtest():
    strategy = parse_strategy_text("低估值质量策略").strategy

    plan = build_manual_review_plan(strategy)

    assert plan.items[0].action == "wait_for_signal"


def test_live_brokerage_mode_is_rejected():
    with pytest.raises(LiveTradingNotAllowed):
        validate_execution_mode("auto_live_trading")
