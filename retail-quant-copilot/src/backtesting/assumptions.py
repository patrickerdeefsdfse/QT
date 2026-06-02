"""Backtest assumptions and warning templates."""

from __future__ import annotations


BACKTEST_ASSUMPTIONS = [
    "使用本地生成的 demo 股票/ETF 数据。",
    "只支持等权或 demo 代理方式，不使用真实资金。",
    "按策略配置的调仓频率调仓。",
    "包含简单交易手续费。",
    "不允许杠杆。",
    "不考虑涨跌停、停牌、分红复权、真实市场冲击、退市和 ST。",
]

BACKTEST_WARNINGS = [
    "使用 demo 数据，不代表真实证券。",
    "未处理涨跌停和停牌。",
    "未处理分红复权。",
    "未完整处理幸存者偏差。",
    "历史回测不代表未来收益。",
]


def build_backtest_warnings(*, rule_count: int, trading_days: int) -> list[str]:
    """Build context-aware warning messages for a backtest."""
    warnings = [*BACKTEST_WARNINGS]
    if rule_count > 6:
        warnings.append("策略规则较多，存在过拟合风险。")
    if trading_days < 252:
        warnings.append("回测周期较短，统计可靠性有限。")
    return warnings
