"""Generate local paper-portfolio review reports."""

from __future__ import annotations

from src.backtesting.schema import BacktestResult
from src.backtesting.reports import format_percent
from src.portfolio.transactions import PaperTrade
from src.risk.schema import RiskDiagnostic
from src.strategy.schema import StrategySpec


DISCIPLINE_KEYWORDS = {
    "追涨": "交易备注中出现追涨倾向，需要复盘是否偏离原计划。",
    "恐慌": "交易备注中出现恐慌情绪，需要复盘是否被短期波动影响。",
    "梭哈": "交易备注中出现高风险表达，需要避免集中押注。",
    "满仓": "交易备注中出现满仓表达，需要检查仓位纪律。",
}


def _format_money(value: float) -> str:
    """Format a money-like number for reports."""
    return f"{value:,.2f}"


def _trade_summary(trades: list[PaperTrade]) -> str:
    """Summarize paper trades."""
    if not trades:
        return "本周没有记录新的模拟交易。"
    buy_count = sum(1 for trade in trades if trade.side == "buy")
    sell_count = sum(1 for trade in trades if trade.side == "sell")
    symbols = sorted({trade.symbol for trade in trades})
    return f"共记录 {len(trades)} 笔模拟交易：买入 {buy_count} 笔，卖出 {sell_count} 笔，涉及标的 {', '.join(symbols)}。"


def detect_discipline_issues(
    trades: list[PaperTrade],
    snapshot: dict,
    strategy: StrategySpec | None = None,
) -> list[str]:
    """Detect simple discipline issues from paper trades and snapshot."""
    issues: list[str] = []
    if snapshot.get("cash", 0.0) < 0:
        issues.append("现金为负，说明存在杠杆或记录错误。")

    weights = snapshot.get("weights", {})
    if strategy is not None:
        max_single = strategy.risk_config.max_single_position
        for symbol, weight in weights.items():
            if weight > max_single:
                issues.append(f"{symbol} 当前持仓权重 {weight:.2%}，超过单一持仓上限 {max_single:.2%}。")

    if len(trades) > 10:
        issues.append("交易笔数较多，需要复盘是否存在过度交易。")

    for trade in trades:
        note = trade.note or ""
        for keyword, message in DISCIPLINE_KEYWORDS.items():
            if keyword in note:
                issues.append(message)

    return list(dict.fromkeys(issues))


def generate_weekly_review_report(
    *,
    strategy: StrategySpec | None,
    snapshot: dict,
    trades: list[PaperTrade],
    backtest: BacktestResult | None = None,
    diagnostics: list[RiskDiagnostic] | None = None,
) -> str:
    """Generate a Chinese weekly review report in Markdown."""
    diagnostics = diagnostics or []
    issues = detect_discipline_issues(trades, snapshot, strategy)
    strategy_name = strategy.strategy_name if strategy is not None else "未绑定策略"
    total_asset = float(snapshot.get("total_asset", 0.0))
    cash = float(snapshot.get("cash", 0.0))
    market_value = float(snapshot.get("market_value", 0.0))
    positions = snapshot.get("positions", {})
    weights = snapshot.get("weights", {})

    position_lines = []
    for symbol, quantity in positions.items():
        weight = weights.get(symbol, 0.0)
        position_lines.append(f"- {symbol}: {quantity} 股，组合内权重 {weight:.2%}")
    positions_text = "\n".join(position_lines) if position_lines else "- 当前没有模拟持仓。"

    issue_text = "\n".join(f"- {issue}" for issue in issues) if issues else "- 未发现明显纪律违背。"
    risk_text = (
        "\n".join(f"- [{item.level}] {item.title}: {item.message}" for item in diagnostics)
        if diagnostics
        else "- 暂无风险诊断记录。"
    )

    if backtest is not None:
        backtest_text = (
            f"- 回测区间：{backtest.start_date} 至 {backtest.end_date}\n"
            f"- 总收益：{format_percent(backtest.metrics.total_return)}\n"
            f"- 最大回撤：{format_percent(backtest.metrics.max_drawdown)}\n"
            f"- 夏普比率：{backtest.metrics.sharpe_ratio:.2f}"
        )
    else:
        backtest_text = "- 暂无回测结果。"

    return f"""# 模拟组合周复盘

## 1. 本周表现

- 绑定策略：{strategy_name}
- 当前现金：{_format_money(cash)}
- 持仓市值：{_format_money(market_value)}
- 当前总资产：{_format_money(total_asset)}
- 当前持仓数量：{len(positions)}

## 2. 模拟交易概览

{_trade_summary(trades)}

## 3. 当前持仓

{positions_text}

## 4. 执行纪律

{issue_text}

## 5. 回测参考

{backtest_text}

## 6. 风险变化

{risk_text}

## 7. 本周总结

本周复盘应重点关注：交易是否符合原策略、仓位是否过度集中、是否因为短期波动做出冲动决策，以及是否需要在下一次模拟前先调整规则。

## 8. 下周关注

- 继续使用 demo 数据和模拟盘训练纪律。
- 对新增交易写清楚买入或卖出的规则依据。
- 如果风险诊断出现 high 级别提示，优先降低集中度或减少交易频率。

风险提示：本复盘仅基于模拟交易记录和 demo 数据，不构成证券投资建议，不代表未来收益。
"""
