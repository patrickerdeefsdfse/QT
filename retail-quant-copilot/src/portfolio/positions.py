"""Position and valuation calculations for paper trading."""

from __future__ import annotations

from collections import defaultdict

from src.portfolio.transactions import PaperTrade


def calculate_positions(trades: list[PaperTrade]) -> dict[str, int]:
    """Calculate current share quantity by symbol."""
    positions: dict[str, int] = defaultdict(int)
    for trade in trades:
        if trade.side == "buy":
            positions[trade.symbol] += trade.quantity
        else:
            positions[trade.symbol] -= trade.quantity
    return {symbol: quantity for symbol, quantity in positions.items() if quantity != 0}


def calculate_cash(
    initial_cash: float,
    trades: list[PaperTrade],
    transaction_cost: float = 0.001,
) -> float:
    """Calculate remaining cash after paper trades."""
    cash = initial_cash
    for trade in trades:
        fee = trade.amount * transaction_cost
        if trade.side == "buy":
            cash -= trade.amount + fee
        else:
            cash += trade.amount - fee
    return cash


def calculate_market_value(
    positions: dict[str, int],
    latest_prices: dict[str, float],
) -> float:
    """Calculate current market value from latest demo prices."""
    return sum(quantity * latest_prices.get(symbol, 0.0) for symbol, quantity in positions.items())


def calculate_position_weights(
    positions: dict[str, int],
    latest_prices: dict[str, float],
) -> dict[str, float]:
    """Calculate position weights within market value."""
    market_values = {
        symbol: quantity * latest_prices.get(symbol, 0.0)
        for symbol, quantity in positions.items()
    }
    total = sum(market_values.values())
    if total <= 0:
        return {}
    return {symbol: value / total for symbol, value in market_values.items()}
