"""Rule-based parser from natural language ideas to StrategySpec."""

from __future__ import annotations

import re

from src.llm.safety_guard import check_user_input
from src.strategy.schema import FilterRule, RiskConfig, StrategySpec, StrategyType
from src.strategy.templates import build_strategy_template
from src.strategy.validator import StrategyValidationResult, validate_strategy_spec


class UnsafeStrategyRequest(ValueError):
    """Raised when a strategy request crosses the safety boundary."""


class StrategyParseResult:
    """Container for parser output and validation feedback."""

    def __init__(
        self,
        strategy: StrategySpec,
        validation: StrategyValidationResult,
        matched_keywords: list[str],
    ) -> None:
        self.strategy = strategy
        self.validation = validation
        self.matched_keywords = matched_keywords


KEYWORD_RULES: dict[StrategyType, list[str]] = {
    "high_dividend_low_volatility": [
        "高股息",
        "高分红",
        "股息",
        "分红",
        "低波动",
        "稳健",
        "红利",
        "dividend",
        "low volatility",
    ],
    "low_valuation_quality": [
        "低估值",
        "便宜",
        "质量",
        "盈利质量",
        "低市盈率",
        "低pe",
        "低pb",
        "roe",
        "valuation",
        "quality",
    ],
    "moving_average_trend": [
        "均线",
        "趋势",
        "上穿",
        "金叉",
        "20日",
        "60日",
        "ma",
        "moving average",
        "trend",
    ],
    "etf_dca": [
        "etf",
        "定投",
        "每月买",
        "每周买",
        "dca",
        "fixed investment",
    ],
}

RISK_PROFILE_CONFIGS = {
    "保守": RiskConfig(
        max_single_position=0.08,
        max_industry_position=0.25,
        max_drawdown_preference=0.12,
        allow_leverage=False,
    ),
    "平衡": RiskConfig(
        max_single_position=0.10,
        max_industry_position=0.30,
        max_drawdown_preference=0.20,
        allow_leverage=False,
    ),
    "进取": RiskConfig(
        max_single_position=0.15,
        max_industry_position=0.40,
        max_drawdown_preference=0.30,
        allow_leverage=False,
    ),
}


def classify_strategy_type(text: str) -> tuple[StrategyType, list[str]]:
    """Classify a strategy idea using deterministic keyword rules."""
    normalized = (text or "").strip().lower()
    scores: dict[StrategyType, list[str]] = {}

    for strategy_type, keywords in KEYWORD_RULES.items():
        matched = [keyword for keyword in keywords if keyword.lower() in normalized]
        if matched:
            scores[strategy_type] = matched

    if not scores:
        return "custom", []

    strategy_type = max(scores, key=lambda item: len(scores[item]))
    return strategy_type, scores[strategy_type]


def _infer_rebalance_frequency(text: str, default: str) -> str:
    """Infer rebalance frequency from user wording."""
    normalized = (text or "").lower()
    if any(keyword in normalized for keyword in ["每天", "每日", "daily"]):
        return "daily"
    if any(keyword in normalized for keyword in ["每周", "周度", "weekly"]):
        return "weekly"
    if any(keyword in normalized for keyword in ["每季", "季度", "quarterly"]):
        return "quarterly"
    if any(keyword in normalized for keyword in ["每月", "月度", "monthly"]):
        return "monthly"
    return default


def _infer_target_holding_count(text: str, default: int) -> int:
    """Infer a target holding count if the user writes an obvious number."""
    match = re.search(r"(\d{1,2})\s*(只|个|支)", text or "")
    if not match:
        return default
    count = int(match.group(1))
    return min(max(count, 1), 100)


def _infer_moving_average_params(text: str, default: dict) -> dict:
    """Infer moving-average parameters from phrases like 5日均线上穿20日均线."""
    params = dict(default)
    numbers = [int(value) for value in re.findall(r"(\d{1,3})\s*日?\s*均线", text or "")]
    if len(numbers) >= 2:
        short_ma, long_ma = sorted(numbers[:2])
        params["short_ma"] = short_ma
        params["long_ma"] = long_ma
    return params


def _infer_etf_dca_params(text: str, default: dict) -> dict:
    """Infer ETF DCA parameters such as fixed monthly investment amount."""
    params = dict(default)
    amount_match = re.search(r"(\d{2,7})\s*(元|块|rmb|cny)", (text or "").lower())
    if amount_match:
        params["fixed_investment_amount"] = int(amount_match.group(1))
    frequency = _infer_rebalance_frequency(text, params.get("frequency", "monthly"))
    params["frequency"] = frequency
    return params


def _apply_strategy_specific_params(strategy: StrategySpec, text: str) -> StrategySpec:
    """Apply conservative strategy-specific params inferred from user wording."""
    if strategy.strategy_type == "moving_average_trend":
        params = _infer_moving_average_params(text, strategy.params)
        short_ma = int(params.get("short_ma", 20))
        long_ma = int(params.get("long_ma", 60))
        strategy.params = params
        strategy.filters = [
            FilterRule(
                field=f"ma_{short_ma}",
                operator=">",
                value=f"ma_{long_ma}",
                description=f"{short_ma} 日均线高于 {long_ma} 日均线。",
            ),
            FilterRule(
                field="close",
                operator=">",
                value=f"ma_{short_ma}",
                description=f"收盘价高于 {short_ma} 日均线。",
            ),
            FilterRule(
                field="volume",
                operator="rank_top",
                value=0.70,
                description="成交量流动性处于前 70%。",
            ),
        ]
    elif strategy.strategy_type == "etf_dca":
        strategy.params = _infer_etf_dca_params(text, strategy.params)
    return strategy


def parse_strategy_text(
    text: str,
    *,
    risk_profile: str = "平衡",
    rebalance_frequency: str | None = None,
    max_single_position: float | None = None,
) -> StrategyParseResult:
    """Parse a user strategy idea into a validated StrategySpec."""
    safety = check_user_input(text)
    if not safety.is_safe:
        raise UnsafeStrategyRequest(safety.safe_reply or safety.reason)

    strategy_type, matched_keywords = classify_strategy_type(text)
    base_strategy = build_strategy_template(strategy_type)
    risk_config = RISK_PROFILE_CONFIGS.get(risk_profile, RISK_PROFILE_CONFIGS["平衡"])
    if max_single_position is not None:
        update = {"max_single_position": max_single_position}
        risk_config = (
            risk_config.model_copy(update=update)
            if hasattr(risk_config, "model_copy")
            else risk_config.copy(update=update)
        )

    selected_frequency = rebalance_frequency or _infer_rebalance_frequency(
        text, base_strategy.rebalance_frequency
    )
    target_holding_count = _infer_target_holding_count(text, base_strategy.target_holding_count)

    strategy = build_strategy_template(
        strategy_type,
        risk_config=risk_config,
        rebalance_frequency=selected_frequency,
        target_holding_count=target_holding_count,
        user_note=text.strip(),
    )
    strategy = _apply_strategy_specific_params(strategy, text)
    validation = validate_strategy_spec(strategy)
    return StrategyParseResult(strategy, validation, matched_keywords)
