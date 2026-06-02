from src.backtesting.engine import run_backtest
from src.risk.diagnostics import diagnose_strategy_risk
from src.risk.rules import (
    check_drawdown_preference,
    check_holding_count,
    check_industry_position_limit,
    check_single_position_limit,
)
from src.strategy.parser import parse_strategy_text


def test_single_position_limit_high_risk():
    diagnostics = check_single_position_limit({"AAA": 0.20}, max_limit=0.10)

    assert diagnostics
    assert diagnostics[0].level == "high"


def test_drawdown_preference_high_risk():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy
    result = run_backtest(strategy, start_date="2023-04-01", end_date="2024-12-31")

    diagnostics = check_drawdown_preference(result, max_drawdown_preference=0.01)

    assert diagnostics[0].level == "high"


def test_holding_count_concentration_warning():
    diagnostics = check_holding_count({"AAA": 1.0})

    assert diagnostics
    assert diagnostics[0].level == "medium"


def test_industry_position_limit_warning():
    diagnostics = check_industry_position_limit(
        {"AAA": 0.25, "EEE": 0.25},
        {"AAA": "Finance", "EEE": "Finance"},
        max_limit=0.30,
    )

    assert diagnostics
    assert diagnostics[0].title == "行业集中度偏高"


def test_diagnose_strategy_risk_returns_diagnostics():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy
    result = run_backtest(strategy, start_date="2023-04-01", end_date="2024-12-31")

    diagnostics = diagnose_strategy_risk(strategy, result)

    assert diagnostics
    assert all(item.level in {"low", "medium", "high"} for item in diagnostics)
