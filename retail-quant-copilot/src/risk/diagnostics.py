"""Risk diagnostic orchestration."""

from __future__ import annotations

import pandas as pd

from src.backtesting.schema import BacktestResult
from src.data_layer.loaders import load_prices
from src.risk.rules import (
    check_abnormal_return,
    check_backtest_period,
    check_drawdown_preference,
    check_holding_count,
    check_industry_position_limit,
    check_rule_complexity,
    check_single_position_limit,
    check_text_safety,
    check_trade_frequency,
    latest_positions_from_backtest,
)
from src.risk.schema import RiskDiagnostic
from src.strategy.schema import StrategySpec


def build_industry_map(prices: pd.DataFrame | None = None) -> dict[str, str]:
    """Build a symbol-to-industry mapping from demo price data."""
    frame = prices.copy() if prices is not None else load_prices()
    return (
        frame.sort_values("date")
        .drop_duplicates("symbol", keep="last")
        .set_index("symbol")["industry"]
        .to_dict()
    )


def diagnose_strategy_risk(
    strategy: StrategySpec,
    result: BacktestResult | None = None,
    *,
    prices: pd.DataFrame | None = None,
) -> list[RiskDiagnostic]:
    """Run the MVP risk rules for a strategy and optional backtest result."""
    diagnostics: list[RiskDiagnostic] = []
    diagnostics.extend(check_rule_complexity(strategy))
    diagnostics.extend(check_text_safety(" ".join(strategy.notes), source="strategy"))

    if result is None:
        return diagnostics

    positions = latest_positions_from_backtest(result)
    industry_map = build_industry_map(prices)

    diagnostics.extend(
        check_single_position_limit(positions, strategy.risk_config.max_single_position)
    )
    diagnostics.extend(
        check_industry_position_limit(positions, industry_map, strategy.risk_config.max_industry_position)
    )
    diagnostics.extend(check_drawdown_preference(result, strategy.risk_config.max_drawdown_preference))
    diagnostics.extend(check_holding_count(positions))
    diagnostics.extend(check_trade_frequency(result))
    diagnostics.extend(check_backtest_period(result))
    diagnostics.extend(check_abnormal_return(result))

    if not diagnostics:
        diagnostics.append(
            RiskDiagnostic(
                level="low",
                title="未发现明显风险",
                message="当前 demo 回测未触发 MVP 风险规则，但这不代表策略没有风险。",
                evidence={},
                suggestion="继续关注真实数据质量、样本外表现和执行纪律。",
            )
        )

    return diagnostics
