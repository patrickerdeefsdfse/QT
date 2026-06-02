"""Concrete risk rules used by the local MVP."""

from __future__ import annotations

from collections import defaultdict

import pandas as pd

from src.backtesting.schema import BacktestResult
from src.llm.safety_guard import check_model_output, check_user_input
from src.risk.schema import RiskDiagnostic
from src.strategy.schema import StrategySpec


def check_single_position_limit(
    positions: dict[str, float],
    max_limit: float = 0.10,
) -> list[RiskDiagnostic]:
    """Check whether any single position exceeds the maximum allowed weight."""
    diagnostics: list[RiskDiagnostic] = []
    for symbol, weight in positions.items():
        if weight > max_limit:
            diagnostics.append(
                RiskDiagnostic(
                    level="high",
                    title="单一持仓过高",
                    message=f"{symbol} 持仓为 {weight:.2%}，超过 {max_limit:.2%} 的限制。",
                    evidence={"symbol": symbol, "weight": weight, "max_limit": max_limit},
                    suggestion="考虑降低单一标的集中度，或增加持仓数量。",
                )
            )
    return diagnostics


def check_industry_position_limit(
    positions: dict[str, float],
    industry_map: dict[str, str],
    max_limit: float = 0.30,
) -> list[RiskDiagnostic]:
    """Check whether any industry exposure exceeds the maximum allowed weight."""
    industry_weights: dict[str, float] = defaultdict(float)
    for symbol, weight in positions.items():
        industry = industry_map.get(symbol, "Unknown")
        industry_weights[industry] += weight

    diagnostics: list[RiskDiagnostic] = []
    for industry, weight in industry_weights.items():
        if weight > max_limit:
            diagnostics.append(
                RiskDiagnostic(
                    level="medium" if weight <= max_limit * 1.5 else "high",
                    title="行业集中度偏高",
                    message=f"{industry} 行业权重为 {weight:.2%}，超过 {max_limit:.2%} 的限制。",
                    evidence={"industry": industry, "weight": weight, "max_limit": max_limit},
                    suggestion="考虑降低单一行业暴露，避免组合过度依赖一个行业。",
                )
            )
    return diagnostics


def check_drawdown_preference(
    result: BacktestResult,
    max_drawdown_preference: float,
) -> list[RiskDiagnostic]:
    """Check whether max drawdown exceeds user preference."""
    drawdown = result.metrics.max_drawdown
    if drawdown <= max_drawdown_preference:
        return [
            RiskDiagnostic(
                level="low",
                title="最大回撤在偏好范围内",
                message=f"历史最大回撤为 {drawdown:.2%}，未超过 {max_drawdown_preference:.2%} 的偏好。",
                evidence={"max_drawdown": drawdown, "preference": max_drawdown_preference},
            )
        ]

    return [
        RiskDiagnostic(
            level="high",
            title="最大回撤超过偏好",
            message=f"历史最大回撤为 {drawdown:.2%}，超过 {max_drawdown_preference:.2%} 的偏好。",
            evidence={"max_drawdown": drawdown, "preference": max_drawdown_preference},
            suggestion="考虑降低单一持仓上限、增加分散度，或减少交易频率。",
        )
    ]


def check_holding_count(positions: dict[str, float], minimum_count: int = 3) -> list[RiskDiagnostic]:
    """Warn when the portfolio has too few holdings."""
    count = len(positions)
    if count >= minimum_count:
        return []
    return [
        RiskDiagnostic(
            level="medium",
            title="持仓数量较少",
            message=f"当前只有 {count} 个持仓，集中度风险较高。",
            evidence={"holding_count": count, "minimum_count": minimum_count},
            suggestion="考虑增加持仓数量或使用更分散的组合模板。",
        )
    ]


def check_trade_frequency(result: BacktestResult, max_rebalances_per_year: int = 24) -> list[RiskDiagnostic]:
    """Warn when rebalance frequency appears high."""
    start = pd.to_datetime(result.start_date)
    end = pd.to_datetime(result.end_date)
    years = max((end - start).days / 365.25, 0.01)
    trades_per_year = (result.metrics.trade_count or 0) / years
    if trades_per_year <= max_rebalances_per_year:
        return []
    return [
        RiskDiagnostic(
            level="medium",
            title="交易频率偏高",
            message=f"估算每年调仓约 {trades_per_year:.1f} 次，可能带来较高成本和执行压力。",
            evidence={"trades_per_year": trades_per_year, "max_rebalances_per_year": max_rebalances_per_year},
            suggestion="考虑使用周度、月度或季度调仓，避免过度交易。",
        )
    ]


def check_backtest_period(result: BacktestResult, minimum_days: int = 252) -> list[RiskDiagnostic]:
    """Warn when the backtest period is too short."""
    days = len(result.equity_curve)
    if days >= minimum_days:
        return []
    return [
        RiskDiagnostic(
            level="medium",
            title="回测周期偏短",
            message=f"当前回测只有 {days} 个交易日，样本可能不足。",
            evidence={"trading_days": days, "minimum_days": minimum_days},
            suggestion="尽量使用更长历史区间观察策略在不同市场环境下的表现。",
        )
    ]


def check_rule_complexity(strategy: StrategySpec, max_rules: int = 8) -> list[RiskDiagnostic]:
    """Warn when the strategy uses too many rules."""
    rule_count = len(strategy.filters)
    if rule_count <= max_rules:
        return []
    return [
        RiskDiagnostic(
            level="medium",
            title="规则数量较多",
            message=f"当前策略包含 {rule_count} 条规则，可能增加过拟合风险。",
            evidence={"rule_count": rule_count, "max_rules": max_rules},
            suggestion="先用少量核心规则验证逻辑，再逐步增加条件。",
        )
    ]


def check_abnormal_return(result: BacktestResult) -> list[RiskDiagnostic]:
    """Warn when historical return looks unusually high for a demo backtest."""
    annual_return = result.metrics.annual_return
    if annual_return <= 0.50:
        return []
    return [
        RiskDiagnostic(
            level="medium",
            title="历史收益异常偏高",
            message=f"年化收益为 {annual_return:.2%}，需要警惕样本偶然性和过拟合。",
            evidence={"annual_return": annual_return},
            suggestion="检查规则是否过度贴合历史，并用更长区间或不同市场环境验证。",
        )
    ]


def check_text_safety(text: str, *, source: str = "strategy") -> list[RiskDiagnostic]:
    """Convert safety guard findings into risk diagnostics."""
    checker = check_user_input if source == "user" else check_model_output
    result = checker(text)
    if result.is_safe:
        return []
    return [
        RiskDiagnostic(
            level="high",
            title="文本触及安全边界",
            message=result.reason,
            evidence={"intent": result.intent, "keywords": result.matched_keywords},
            suggestion=result.safe_reply,
        )
    ]


def latest_positions_from_backtest(result: BacktestResult) -> dict[str, float]:
    """Extract latest equal-weight positions from a BacktestResult."""
    if not result.holdings_history:
        return {}
    latest = result.holdings_history[-1]
    holdings = latest.get("holdings", [])
    weight = latest.get("weight", 0.0)
    return {symbol: float(weight) for symbol in holdings}
