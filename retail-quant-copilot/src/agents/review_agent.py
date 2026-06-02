"""Review agent wrapper."""

from __future__ import annotations

from src.backtesting.schema import BacktestResult
from src.portfolio.transactions import PaperTrade
from src.review.weekly_report import generate_weekly_review_report
from src.risk.schema import RiskDiagnostic
from src.strategy.schema import StrategySpec


def generate_review(
    *,
    strategy: StrategySpec | None,
    snapshot: dict,
    trades: list[PaperTrade],
    backtest: BacktestResult | None = None,
    diagnostics: list[RiskDiagnostic] | None = None,
) -> str:
    """Generate a local weekly review report."""
    return generate_weekly_review_report(
        strategy=strategy,
        snapshot=snapshot,
        trades=trades,
        backtest=backtest,
        diagnostics=diagnostics,
    )
