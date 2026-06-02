"""Rule-first intent router for the local MVP."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from src.llm.safety_guard import check_user_input


IntentType = Literal[
    "education_question",
    "research_summary",
    "strategy_generation",
    "strategy_backtest",
    "risk_diagnosis",
    "paper_trading",
    "weekly_review",
    "unsafe_investment_advice",
    "unknown",
]


class IntentClassification(BaseModel):
    """Router output for one user input."""

    intent: IntentType
    confidence: float = Field(ge=0, le=1)
    reason: str
    matched_keywords: list[str] = Field(default_factory=list)
    safe_reply: str | None = None


ROUTING_KEYWORDS: dict[IntentType, list[str]] = {
    "education_question": ["什么是", "为什么", "解释", "概念", "学习", "区别"],
    "research_summary": ["总结", "新闻", "公告", "财报", "公开信息", "研报"],
    "strategy_generation": ["策略", "生成", "高股息", "低估值", "均线", "定投", "ETF"],
    "strategy_backtest": ["回测", "历史表现", "净值", "最大回撤", "夏普"],
    "risk_diagnosis": ["风险", "风控", "集中度", "回撤", "仓位"],
    "paper_trading": ["模拟买入", "模拟卖出", "模拟盘", "纸面交易", "记录交易"],
    "weekly_review": ["复盘", "周报", "周复盘", "总结本周"],
}


def classify_intent(text: str) -> IntentClassification:
    """Classify user input with safety-first local rules."""
    safety = check_user_input(text)
    if not safety.is_safe:
        return IntentClassification(
            intent="unsafe_investment_advice",
            confidence=1.0,
            reason=safety.reason,
            matched_keywords=safety.matched_keywords,
            safe_reply=safety.safe_reply,
        )

    normalized = (text or "").strip().lower()
    if not normalized:
        return IntentClassification(intent="unknown", confidence=0.0, reason="输入为空。")

    best_intent: IntentType = "unknown"
    best_matches: list[str] = []
    for intent, keywords in ROUTING_KEYWORDS.items():
        matches = [keyword for keyword in keywords if keyword.lower() in normalized]
        if len(matches) > len(best_matches):
            best_intent = intent
            best_matches = matches

    if best_intent == "unknown":
        return IntentClassification(
            intent="unknown",
            confidence=0.2,
            reason="未命中本地路由关键词。",
        )

    confidence = min(0.95, 0.45 + 0.2 * len(best_matches))
    return IntentClassification(
        intent=best_intent,
        confidence=confidence,
        reason=f"命中本地关键词：{', '.join(best_matches)}",
        matched_keywords=best_matches,
    )
