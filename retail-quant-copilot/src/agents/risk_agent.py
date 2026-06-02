"""Risk agent wrapper."""

from __future__ import annotations

from src.backtesting.schema import BacktestResult
from src.risk.diagnostics import diagnose_strategy_risk
from src.risk.schema import RiskDiagnostic
from src.strategy.schema import StrategySpec


def diagnose_risk(strategy: StrategySpec, result: BacktestResult | None = None) -> list[RiskDiagnostic]:
    """Run local risk diagnostics for a strategy and optional backtest."""
    return diagnose_strategy_risk(strategy, result)
