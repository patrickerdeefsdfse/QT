"""Execution policy for paper trading and future manual workflows."""

from __future__ import annotations

from typing import Literal


AllowedExecutionMode = Literal["paper_trading", "manual_review_plan"]


class LiveTradingNotAllowed(RuntimeError):
    """Raised when code attempts to enable live brokerage execution."""


def is_live_trading_allowed() -> bool:
    """Return whether live brokerage execution is allowed in this project."""
    return False


def validate_execution_mode(mode: str) -> AllowedExecutionMode:
    """Allow only paper trading or manually reviewed plans."""
    if mode in {"paper_trading", "manual_review_plan"}:
        return mode  # type: ignore[return-value]
    raise LiveTradingNotAllowed(
        "本项目不启用自动实盘下单或券商账户连接。"
        "允许的执行形态仅限模拟盘和人工确认前的交易计划。"
    )
