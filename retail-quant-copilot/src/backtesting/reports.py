"""Plain-language reporting helpers for local backtests."""

from __future__ import annotations

from src.backtesting.schema import BacktestResult
from src.strategy.schema import StrategySpec


def format_percent(value: float) -> str:
    """Format a decimal value as a percentage."""
    return f"{value:.2%}"


def explain_backtest_result(strategy: StrategySpec, result: BacktestResult) -> str:
    """Generate a concise Chinese explanation for a backtest result."""
    metrics = result.metrics
    return (
        f"策略：{strategy.strategy_name}\n\n"
        f"区间：{result.start_date} 至 {result.end_date}\n\n"
        f"- 总收益：{format_percent(metrics.total_return)}\n"
        f"- 年化收益：{format_percent(metrics.annual_return)}\n"
        f"- 最大回撤：{format_percent(metrics.max_drawdown)}\n"
        f"- 年化波动率：{format_percent(metrics.volatility)}\n"
        f"- 夏普比率：{metrics.sharpe_ratio:.2f}\n"
        f"- 胜率：{format_percent(metrics.win_rate or 0.0)}\n\n"
        "这些指标只描述 demo 历史区间内的规则表现，不代表未来收益，也不构成任何实盘建议。"
    )
