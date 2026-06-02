"""Paper-trading account operations."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.portfolio.positions import (
    calculate_cash,
    calculate_market_value,
    calculate_position_weights,
    calculate_positions,
)
from src.portfolio.transactions import PaperTrade, trade_to_dict


class PaperTradeResult(BaseModel):
    """Result returned after trying to add a paper trade."""

    success: bool
    message: str
    cash: float
    trades: list[PaperTrade] = Field(default_factory=list)


def add_paper_trade(
    initial_cash: float,
    trades: list[PaperTrade],
    trade: PaperTrade,
    transaction_cost: float = 0.001,
) -> PaperTradeResult:
    """Add one paper trade while preventing leverage and invalid sells."""
    current_cash = calculate_cash(initial_cash, trades, transaction_cost)
    positions = calculate_positions(trades)
    fee = trade.amount * transaction_cost

    if trade.side == "buy":
        total_cost = trade.amount + fee
        if total_cost > current_cash:
            return PaperTradeResult(
                success=False,
                message="模拟买入失败：现金不足，MVP 不允许负现金或杠杆。",
                cash=current_cash,
                trades=trades,
            )
    else:
        available_quantity = positions.get(trade.symbol, 0)
        if trade.quantity > available_quantity:
            return PaperTradeResult(
                success=False,
                message="模拟卖出失败：卖出数量超过当前持仓。",
                cash=current_cash,
                trades=trades,
            )

    updated_trades = [*trades, trade]
    updated_cash = calculate_cash(initial_cash, updated_trades, transaction_cost)
    return PaperTradeResult(
        success=True,
        message="模拟交易已记录。该记录不代表真实交易，也不会连接券商。",
        cash=updated_cash,
        trades=updated_trades,
    )


def build_portfolio_snapshot(
    initial_cash: float,
    trades: list[PaperTrade],
    latest_prices: dict[str, float],
    transaction_cost: float = 0.001,
) -> dict:
    """Build a paper portfolio snapshot for UI and review reports."""
    cash = calculate_cash(initial_cash, trades, transaction_cost)
    positions = calculate_positions(trades)
    market_value = calculate_market_value(positions, latest_prices)
    weights = calculate_position_weights(positions, latest_prices)
    total_asset = cash + market_value
    return {
        "cash": cash,
        "positions": positions,
        "market_value": market_value,
        "total_asset": total_asset,
        "weights": weights,
        "trades": [trade_to_dict(trade) for trade in trades],
    }
