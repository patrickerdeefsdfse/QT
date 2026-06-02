"""Curated beginner-friendly strategy examples."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StrategyExample:
    """One sample prompt users can start from."""

    name: str
    prompt: str
    suitable_for: str
    watch_out: str


STRATEGY_EXAMPLES = [
    StrategyExample(
        name="单票价格阈值",
        prompt="麦格米特低于 30 买入，高于 40 卖出，帮我回测并解释风险",
        suitable_for="想验证一个简单买卖规则的新手",
        watch_out="单票风险高，阈值很容易过拟合历史价格。",
    ),
    StrategyExample(
        name="低估值质量",
        prompt="帮我做一个保守的低估值质量策略，关注低 PE、低 PB、ROE 稳定，最多持有 6 只",
        suitable_for="想做基本面选股和分散持有的用户",
        watch_out="需要更完整财务数据，不能只看一个 PE。",
    ),
    StrategyExample(
        name="均线趋势",
        prompt="20 日均线上穿 60 日均线，每周检查一次，单只仓位不超过 10%",
        suitable_for="想学习技术趋势规则的用户",
        watch_out="震荡市场容易反复交易，需要滑点和样本外验证。",
    ),
    StrategyExample(
        name="高股息低波动",
        prompt="帮我做一个稳健高股息低波动策略，每月调仓，控制回撤",
        suitable_for="偏保守、关注分红和波动控制的用户",
        watch_out="高股息可能来自股价下跌，仍要看现金流和负债。",
    ),
]


def strategy_examples_as_rows() -> list[dict[str, str]]:
    """Return UI rows for examples."""
    return [
        {
            "策略范例": item.name,
            "可直接复制的问题": item.prompt,
            "适合谁": item.suitable_for,
            "注意事项": item.watch_out,
        }
        for item in STRATEGY_EXAMPLES
    ]
