"""Conservative local strategy templates for the MVP."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from src.strategy.schema import FilterRule, RiskConfig, StrategySpec, StrategyType


COMMON_NOTES = [
    "本策略仅基于 demo 数据和规则模板生成，不构成投资建议。",
    "历史回测结果不代表未来收益。",
    "所有指标必须由代码计算，不能由 LLM 编造。",
]


def _rule(field: str, operator: str, value: Any, description: str) -> FilterRule:
    """Create a filter rule with a readable description."""
    return FilterRule(field=field, operator=operator, value=value, description=description)


TEMPLATE_DEFINITIONS: dict[StrategyType, dict[str, Any]] = {
    "high_dividend_low_volatility": {
        "strategy_id": "template_high_dividend_low_volatility",
        "strategy_name": "高股息低波动策略",
        "strategy_type": "high_dividend_low_volatility",
        "description": "偏稳健模板：优先选择股息率较高、波动较低、盈利连续为正的 demo 标的。",
        "universe": "demo_stock_universe",
        "filters": [
            _rule("dividend_yield", ">=", 0.03, "股息率不低于 3%。"),
            _rule("volatility_60d", "<=", 0.25, "60 日波动率不高于 25%。"),
            _rule("net_profit_positive_years", ">=", 3, "近几年净利润持续为正。"),
            _rule("operating_cashflow_positive", "==", True, "经营现金流为正。"),
            _rule("roe", ">=", 0.08, "ROE 不低于 8%。"),
        ],
        "params": {"min_dividend_yield": 0.03, "max_volatility_60d": 0.25},
        "rebalance_frequency": "monthly",
        "weighting_method": "equal_weight",
        "target_holding_count": 6,
        "risk_config": RiskConfig(max_single_position=0.12, max_industry_position=0.35),
    },
    "low_valuation_quality": {
        "strategy_id": "template_low_valuation_quality",
        "strategy_name": "低估值质量策略",
        "strategy_type": "low_valuation_quality",
        "description": "估值与质量结合模板：关注估值相对较低且盈利质量较稳定的 demo 标的。",
        "universe": "demo_stock_universe",
        "filters": [
            _rule("pe", "<=", 15, "市盈率不高于 15。"),
            _rule("pb", "<=", 2.0, "市净率不高于 2。"),
            _rule("roe", ">=", 0.10, "ROE 不低于 10%。"),
            _rule("asset_liability_ratio", "<=", 0.75, "资产负债率不高于 75%。"),
            _rule("net_profit_positive_years", ">=", 3, "净利润连续为正。"),
        ],
        "params": {"max_pe": 15, "max_pb": 2.0, "min_roe": 0.10},
        "rebalance_frequency": "monthly",
        "weighting_method": "equal_weight",
        "target_holding_count": 6,
        "risk_config": RiskConfig(max_single_position=0.12, max_industry_position=0.35),
    },
    "moving_average_trend": {
        "strategy_id": "template_moving_average_trend",
        "strategy_name": "均线趋势策略",
        "strategy_type": "moving_average_trend",
        "description": "趋势跟随模板：用短期均线和中期均线的相对关系描述趋势，不预测明天涨跌。",
        "universe": "demo_stock_universe",
        "filters": [
            _rule("ma_20", ">", "ma_60", "20 日均线高于 60 日均线。"),
            _rule("close", ">", "ma_20", "收盘价高于 20 日均线。"),
            _rule("volume", "rank_top", 0.70, "成交量流动性处于前 70%。"),
        ],
        "params": {"short_ma": 20, "long_ma": 60},
        "rebalance_frequency": "weekly",
        "weighting_method": "equal_weight",
        "target_holding_count": 5,
        "risk_config": RiskConfig(max_single_position=0.10, max_industry_position=0.30),
    },
    "etf_dca": {
        "strategy_id": "template_etf_dca",
        "strategy_name": "ETF 定投策略",
        "strategy_type": "etf_dca",
        "description": "纪律训练模板：按固定频率投入模拟资金，重点观察长期纪律和回撤承受能力。",
        "universe": "demo_etf_universe",
        "filters": [
            _rule("is_etf", "==", True, "仅选择 demo ETF 标的。"),
        ],
        "params": {"fixed_investment_amount": 1000, "frequency": "monthly"},
        "rebalance_frequency": "monthly",
        "weighting_method": "equal_weight",
        "target_holding_count": 1,
        "risk_config": RiskConfig(max_single_position=1.0, max_industry_position=1.0),
    },
    "custom": {
        "strategy_id": "template_custom",
        "strategy_name": "自定义保守策略",
        "strategy_type": "custom",
        "description": "未命中特定模板时使用的保守结构，后续可由用户继续补充规则。",
        "universe": "demo_stock_universe",
        "filters": [
            _rule("net_profit_positive_years", ">=", 2, "先要求基本盈利稳定。"),
            _rule("volatility_60d", "<=", 0.35, "避免过高波动。"),
        ],
        "params": {},
        "rebalance_frequency": "monthly",
        "weighting_method": "equal_weight",
        "target_holding_count": 5,
        "risk_config": RiskConfig(max_single_position=0.10, max_industry_position=0.30),
    },
}


def build_strategy_template(
    strategy_type: StrategyType,
    *,
    risk_config: RiskConfig | None = None,
    rebalance_frequency: str | None = None,
    target_holding_count: int | None = None,
    user_note: str | None = None,
) -> StrategySpec:
    """Build a StrategySpec from a local template and optional overrides."""
    definition = deepcopy(TEMPLATE_DEFINITIONS[strategy_type])
    definition["notes"] = [*COMMON_NOTES]

    if risk_config is not None:
        definition["risk_config"] = risk_config
    if rebalance_frequency is not None:
        definition["rebalance_frequency"] = rebalance_frequency
    if target_holding_count is not None:
        definition["target_holding_count"] = target_holding_count
    if user_note:
        definition["notes"].append(f"用户原始想法：{user_note}")

    return StrategySpec(**definition)


def list_template_names() -> dict[str, str]:
    """Return template type to display-name mapping."""
    return {
        key: value["strategy_name"]
        for key, value in TEMPLATE_DEFINITIONS.items()
        if key != "custom"
    }
