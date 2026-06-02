"""Pydantic schemas for structured strategy ideas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


FilterOperator = Literal[
    ">",
    ">=",
    "<",
    "<=",
    "==",
    "!=",
    "in",
    "not_in",
    "rank_top",
    "rank_bottom",
]

StrategyType = Literal[
    "high_dividend_low_volatility",
    "low_valuation_quality",
    "moving_average_trend",
    "etf_dca",
    "custom",
]


class FilterRule(BaseModel):
    """One rule used to select or rank securities in a strategy."""

    field: str
    operator: FilterOperator
    value: Any
    description: str | None = None


class RiskConfig(BaseModel):
    """Risk preferences attached to a strategy."""

    max_single_position: float = Field(default=0.10, ge=0.01, le=1)
    max_industry_position: float = Field(default=0.30, ge=0.01, le=1)
    max_drawdown_preference: float = Field(default=0.20, ge=0.01, le=1)
    allow_leverage: bool = False


class StrategySpec(BaseModel):
    """Structured representation of a user's strategy idea."""

    strategy_id: str
    strategy_name: str
    strategy_type: StrategyType
    description: str
    market: Literal["demo", "A_share", "HK", "US"] = "demo"
    universe: str
    filters: list[FilterRule] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    rebalance_frequency: Literal["daily", "weekly", "monthly", "quarterly"] = "monthly"
    weighting_method: Literal["equal_weight", "market_cap_weight", "score_weight", "fixed_amount"] = (
        "equal_weight"
    )
    target_holding_count: int = Field(default=10, ge=1, le=100)
    transaction_cost: float = Field(default=0.001, ge=0, le=0.05)
    risk_config: RiskConfig = Field(default_factory=RiskConfig)
    benchmark: str = "DEMO_INDEX"
    notes: list[str] = Field(default_factory=list)


def model_to_dict(model: BaseModel) -> dict[str, Any]:
    """Return a dict for Pydantic v1 and v2 models."""
    return model.model_dump() if hasattr(model, "model_dump") else model.dict()
