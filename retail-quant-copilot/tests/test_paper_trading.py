from src.portfolio.paper_trading import add_paper_trade, build_portfolio_snapshot
from src.portfolio.transactions import PaperTrade


def test_buy_trade_reduces_cash_and_creates_position():
    trade = PaperTrade(date="2024-01-05", symbol="AAA", side="buy", quantity=100, price=10)

    result = add_paper_trade(2000, [], trade)
    snapshot = build_portfolio_snapshot(2000, result.trades, {"AAA": 11})

    assert result.success
    assert snapshot["positions"]["AAA"] == 100
    assert snapshot["cash"] < 1000
    assert snapshot["total_asset"] > snapshot["cash"]


def test_buy_trade_rejects_negative_cash():
    trade = PaperTrade(date="2024-01-05", symbol="AAA", side="buy", quantity=300, price=10)

    result = add_paper_trade(2000, [], trade)

    assert not result.success
    assert "现金不足" in result.message


def test_sell_trade_rejects_more_than_position():
    buy = PaperTrade(date="2024-01-05", symbol="AAA", side="buy", quantity=100, price=10)
    buy_result = add_paper_trade(2000, [], buy)
    sell = PaperTrade(date="2024-01-06", symbol="AAA", side="sell", quantity=200, price=11)

    sell_result = add_paper_trade(2000, buy_result.trades, sell)

    assert not sell_result.success
    assert "超过当前持仓" in sell_result.message


def test_sell_trade_increases_cash_and_reduces_position():
    buy = PaperTrade(date="2024-01-05", symbol="AAA", side="buy", quantity=100, price=10)
    buy_result = add_paper_trade(2000, [], buy)
    sell = PaperTrade(date="2024-01-06", symbol="AAA", side="sell", quantity=40, price=11)

    sell_result = add_paper_trade(2000, buy_result.trades, sell)
    snapshot = build_portfolio_snapshot(2000, sell_result.trades, {"AAA": 11})

    assert sell_result.success
    assert snapshot["positions"]["AAA"] == 60
