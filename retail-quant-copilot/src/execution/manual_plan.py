"""Manual review plans derived from strategies, backtests, and diagnostics."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.backtesting.schema import BacktestResult
from src.execution.policy import validate_execution_mode
from src.risk.schema import RiskDiagnostic
from src.strategy.schema import StrategySpec


PlanAction = Literal["review_holding", "review_risk", "wait_for_signal", "rebalance_review"]


class ManualPlanItem(BaseModel):
    """One item in a manually reviewed plan."""

    action: PlanAction
    symbol: str | None = None
    target_weight: float | None = None
    reason: str
    risk_note: str


class ManualReviewPlan(BaseModel):
    """A non-executable plan for human review."""

    generated_at: str
    mode: Literal["manual_review_plan"] = "manual_review_plan"
    strategy_name: str
    items: list[ManualPlanItem] = Field(default_factory=list)
    blocked_actions: list[str] = Field(default_factory=list)
    disclaimer: str


def build_manual_review_plan(
    strategy: StrategySpec,
    *,
    backtest: BacktestResult | None = None,
    diagnostics: list[RiskDiagnostic] | None = None,
) -> ManualReviewPlan:
    """Build a human-review plan without any live-trading capability."""
    validate_execution_mode("manual_review_plan")
    diagnostics = diagnostics or []
    items: list[ManualPlanItem] = []

    latest_holdings = backtest.holdings_history[-1] if backtest and backtest.holdings_history else None
    if latest_holdings:
        holdings = latest_holdings.get("holdings", [])
        weight = latest_holdings.get("weight")
        weights = latest_holdings.get("weights", {})
        for symbol in holdings:
            target_weight = weights.get(symbol, weight if weight is not None else None)
            items.append(
                ManualPlanItem(
                    action="review_holding",
                    symbol=symbol,
                    target_weight=target_weight,
                    reason="该标的来自最近一次 demo 回测或定投模拟持仓。",
                    risk_note="仅供人工复核，不是买卖建议，也不会自动下单。",
                )
            )
    else:
        items.append(
            ManualPlanItem(
                action="wait_for_signal",
                reason="当前没有可复核持仓，建议先运行回测或继续观察规则信号。",
                risk_note="没有信号时保持等待，避免为了交易而交易。",
            )
        )

    for diagnostic in diagnostics:
        if diagnostic.level in {"high", "medium"}:
            items.append(
                ManualPlanItem(
                    action="review_risk",
                    reason=f"{diagnostic.title}: {diagnostic.message}",
                    risk_note=diagnostic.suggestion or "需要人工判断是否降低风险暴露。",
                )
            )

    return ManualReviewPlan(
        generated_at=datetime.now().isoformat(timespec="seconds"),
        strategy_name=strategy.strategy_name,
        items=items,
        blocked_actions=[
            "自动实盘下单",
            "连接真实券商账户",
            "根据计划直接买入或卖出具体证券",
            "承诺收益或预测短期涨跌",
        ],
        disclaimer=(
            "本计划仅用于人工复核、学习和模拟盘训练，不构成证券投资建议，"
            "不会连接券商，也不会产生真实订单。"
        ),
    )


def manual_plan_to_markdown(plan: ManualReviewPlan) -> str:
    """Render a manual review plan as Markdown."""
    lines = [
        "# 人工确认前计划",
        "",
        f"- 生成时间：{plan.generated_at}",
        f"- 绑定策略：{plan.strategy_name}",
        f"- 模式：{plan.mode}",
        "",
        "## 待人工复核事项",
    ]
    for index, item in enumerate(plan.items, start=1):
        symbol_text = f" `{item.symbol}`" if item.symbol else ""
        weight_text = (
            f"，参考权重 {item.target_weight:.2%}" if item.target_weight is not None else ""
        )
        lines.append(f"{index}. `{item.action}`{symbol_text}{weight_text}：{item.reason}")
        lines.append(f"   风险备注：{item.risk_note}")

    lines.extend(["", "## 明确禁止"])
    for action in plan.blocked_actions:
        lines.append(f"- {action}")
    lines.extend(["", f"风险提示：{plan.disclaimer}"])
    return "\n".join(lines)
