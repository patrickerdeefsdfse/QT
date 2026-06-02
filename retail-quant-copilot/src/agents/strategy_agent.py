"""Strategy agent wrapper around the local parser."""

from __future__ import annotations

from src.strategy.parser import StrategyParseResult, parse_strategy_text


def generate_strategy(text: str) -> StrategyParseResult:
    """Generate a StrategySpec from user text using local rules."""
    return parse_strategy_text(text)
