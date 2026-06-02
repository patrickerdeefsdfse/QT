"""Paper-trading transaction models and validation."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PaperTrade(BaseModel):
    """One paper-trading transaction."""

    date: str
    symbol: str
    side: Literal["buy", "sell"]
    quantity: int = Field(gt=0)
    price: float = Field(gt=0)
    note: str = ""

    @property
    def amount(self) -> float:
        """Return notional trade amount before costs."""
        return self.quantity * self.price


def trade_to_dict(trade: PaperTrade) -> dict:
    """Return a dict for Pydantic v1 and v2 models."""
    return trade.model_dump() if hasattr(trade, "model_dump") else trade.dict()
