"""Validation and friendly warnings for StrategySpec."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.strategy.schema import StrategySpec


class StrategyValidationResult(BaseModel):
    """Validation result used by UI and tests."""

    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def validate_strategy_spec(strategy: StrategySpec) -> StrategyValidationResult:
    """Validate strategy rules beyond Pydantic field constraints."""
    errors: list[str] = []
    warnings: list[str] = []

    if strategy.market != "demo":
        warnings.append("MVP 阶段建议优先使用 demo 市场，避免误解为真实交易建议。")

    if strategy.risk_config.allow_leverage:
        errors.append("MVP 不允许杠杆。")

    if strategy.target_holding_count < 3 and strategy.strategy_type != "etf_dca":
        warnings.append("持仓数量较少，可能带来集中度风险。")

    if strategy.risk_config.max_single_position > 0.20 and strategy.strategy_type != "etf_dca":
        warnings.append("单一持仓上限偏高，可能放大个股风险。")

    if strategy.rebalance_frequency == "daily":
        warnings.append("日度调仓可能带来较高交易频率和交易成本。")

    if len(strategy.filters) > 8:
        warnings.append("规则数量较多，后续回测时要警惕过拟合。")

    if not any("不构成投资建议" in note for note in strategy.notes):
        warnings.append("策略说明缺少风险边界提醒。")

    return StrategyValidationResult(is_valid=not errors, errors=errors, warnings=warnings)


def explain_strategy_for_beginner(strategy: StrategySpec) -> str:
    """Generate a plain-language explanation for a StrategySpec."""
    rule_lines = []
    for rule in strategy.filters:
        description = rule.description or f"{rule.field} {rule.operator} {rule.value}"
        rule_lines.append(f"- {description}")

    rules_text = "\n".join(rule_lines) if rule_lines else "- 暂无筛选规则。"
    return (
        f"策略名称：{strategy.strategy_name}\n\n"
        f"这不是系统推荐买卖某只股票，而是把你的想法整理成可检查的规则模板。\n\n"
        f"核心逻辑：{strategy.description}\n\n"
        f"主要规则：\n{rules_text}\n\n"
        f"调仓频率：{strategy.rebalance_frequency}；"
        f"持仓数量目标：{strategy.target_holding_count}；"
        f"单一持仓上限：{strategy.risk_config.max_single_position:.0%}。\n\n"
        "提醒：后续必须用代码回测和风控诊断来检查它，历史结果不代表未来收益。"
    )
