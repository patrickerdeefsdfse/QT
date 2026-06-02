"""Local fallback responses when no LLM API key is configured."""

from __future__ import annotations

from pydantic import BaseModel

from src.agents.education_agent import answer_education_question
from src.agents.router_agent import classify_intent
from src.agents.strategy_agent import generate_strategy
from src.strategy.schema import model_to_dict


class LocalFallbackResponse(BaseModel):
    """Response returned by the local fallback layer."""

    intent: str
    answer: str
    payload: dict | None = None


def answer_with_local_fallback(text: str) -> LocalFallbackResponse:
    """Answer a user input using only deterministic local tools."""
    route = classify_intent(text)
    if route.intent == "unsafe_investment_advice":
        return LocalFallbackResponse(intent=route.intent, answer=route.safe_reply or route.reason)
    if route.intent == "education_question":
        return LocalFallbackResponse(intent=route.intent, answer=answer_education_question(text))
    if route.intent in {"strategy_generation", "strategy_backtest"}:
        parsed = generate_strategy(text)
        data = model_to_dict(parsed.strategy)
        return LocalFallbackResponse(
            intent=route.intent,
            answer=f"已生成策略模板：{parsed.strategy.strategy_name}。请在回测页用 demo 数据验证。",
            payload=data,
        )
    return LocalFallbackResponse(
        intent=route.intent,
        answer="当前本地 fallback 已识别你的意图，但该能力请在对应页面使用：数据预览、策略生成、回测、风控、模拟盘或复盘报告。",
    )
