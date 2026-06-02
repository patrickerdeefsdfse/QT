from src.portfolio.paper_trading import add_paper_trade, build_portfolio_snapshot
from src.portfolio.transactions import PaperTrade
from src.review.weekly_report import detect_discipline_issues, generate_weekly_review_report
from src.strategy.parser import parse_strategy_text


def test_detect_discipline_issue_for_position_limit():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy
    snapshot = {
        "cash": 1000,
        "positions": {"AAA": 100},
        "market_value": 1000,
        "total_asset": 2000,
        "weights": {"AAA": 1.0},
    }

    issues = detect_discipline_issues([], snapshot, strategy)

    assert issues
    assert "超过单一持仓上限" in issues[0]


def test_generate_weekly_review_report_contains_core_sections():
    strategy = parse_strategy_text("稳健高股息低波动策略").strategy
    trade = PaperTrade(date="2024-01-05", symbol="AAA", side="buy", quantity=100, price=10)
    result = add_paper_trade(2000, [], trade)
    snapshot = build_portfolio_snapshot(2000, result.trades, {"AAA": 11})

    report = generate_weekly_review_report(
        strategy=strategy,
        snapshot=snapshot,
        trades=result.trades,
    )

    assert "# 模拟组合周复盘" in report
    assert "执行纪律" in report
    assert "风险提示" in report
