"""Optional LLM client facade with DeepSeek support and safe fallback."""

from __future__ import annotations

import os

from src.llm.deepseek_client import DeepSeekAPIError, call_deepseek_chat, has_deepseek_configured
from src.llm.local_fallback import LocalFallbackResponse, answer_with_local_fallback
from src.llm.safety_guard import check_model_output, check_user_input


def has_configured_llm() -> bool:
    """Return whether any supported LLM API key is configured."""
    return has_deepseek_configured() or bool(os.getenv("OPENAI_API_KEY"))


def configured_llm_provider() -> str:
    """Return the preferred configured LLM provider name."""
    if has_deepseek_configured():
        return "DeepSeek"
    if os.getenv("OPENAI_API_KEY"):
        return "OpenAI key detected, but this build currently uses DeepSeek or local fallback"
    return "local fallback"


def _deepseek_messages(text: str, *, context: str | None = None, system_prompt: str | None = None) -> list[dict[str, str]]:
    """Build safe DeepSeek messages for investment education and research."""
    system = system_prompt or (
        "你是一个面向个人投资者的投研助手。你只能基于公开信息、用户提供内容和检索上下文做解释、"
        "整理、风险提示和学习辅助。不得给出个股买卖建议、收益承诺、涨跌预测、内幕消息或真实下单指令。"
        "回答要结构化、谨慎、标明局限性。"
    )
    user = text if not context else f"检索上下文：\n{context}\n\n用户问题：\n{text}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def generate_response(
    text: str,
    *,
    prefer_llm: bool = False,
    context: str | None = None,
    system_prompt: str | None = None,
) -> LocalFallbackResponse:
    """Generate a safe response, using DeepSeek when requested and configured."""
    input_check = check_user_input(text)
    if not input_check.is_safe:
        return LocalFallbackResponse(
            intent="unsafe_investment_advice",
            answer=input_check.safe_reply or input_check.reason,
            payload=None,
        )

    if prefer_llm and has_deepseek_configured():
        try:
            answer = call_deepseek_chat(
                _deepseek_messages(text, context=context, system_prompt=system_prompt)
            )
            safety = check_model_output(answer)
            if not safety.is_safe:
                return LocalFallbackResponse(
                    intent="unsafe_investment_advice",
                    answer=safety.safe_reply or safety.reason,
                    payload={"provider": "DeepSeek", "blocked": True},
                )
            return LocalFallbackResponse(
                intent="llm_response",
                answer=answer,
                payload={"provider": "DeepSeek"},
            )
        except DeepSeekAPIError as exc:
            response = answer_with_local_fallback(text)
            response.payload = {
                **(response.payload or {}),
                "provider": "local fallback",
                "llm_error": str(exc),
            }
            return response

    response = answer_with_local_fallback(text)
    safety = check_model_output(response.answer)
    if not safety.is_safe:
        return LocalFallbackResponse(
            intent="unsafe_investment_advice",
            answer=safety.safe_reply or safety.reason,
            payload=None,
        )
    return response
