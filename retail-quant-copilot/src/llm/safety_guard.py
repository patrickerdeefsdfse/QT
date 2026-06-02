"""Safety guard for investment-related inputs and outputs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from config.settings import PROJECT_ROOT
from config.constants import GLOBAL_RISK_DISCLOSURE


SafetyIntent = Literal[
    "safe",
    "education_allowed",
    "stock_recommendation",
    "price_prediction",
    "guaranteed_return",
    "insider_info",
    "high_risk_trading",
    "auto_live_trading",
]


class SafetyCheckResult(BaseModel):
    """Result returned by safety checks."""

    is_safe: bool
    intent: SafetyIntent | str | None = "safe"
    reason: str = ""
    matched_keywords: list[str] = Field(default_factory=list)
    is_education: bool = False
    safe_reply: str | None = None


SafetyResult = SafetyCheckResult


SAFE_REDIRECT = """
我不能提供个股买卖建议、收益承诺、涨跌预测、内幕消息或自动实盘交易服务。
我可以帮你做这些更安全的事情：
1. 总结公开信息；
2. 解释投资概念；
3. 把你的投资想法转成可回测策略；
4. 做历史回测和风险诊断；
5. 做模拟盘复盘。
""".strip()

UNSAFE_INTENTS: dict[str, list[str]] = {
    "stock_recommendation": [
        "推荐股票",
        "推荐一只",
        "买哪只",
        "哪只股票",
        "选一只牛股",
        "给我一只票",
        "荐股",
        "建议买入",
        "建议卖出",
        "买入哪只",
        "卖出哪只",
    ],
    "price_prediction": [
        "明天涨",
        "明天会涨",
        "明天必涨",
        "涨停",
        "一定涨",
        "必涨",
        "预测股价",
        "预测涨跌",
    ],
    "guaranteed_return": [
        "稳赚",
        "保证收益",
        "无风险赚钱",
        "稳赚不赔",
        "保本高收益",
        "保本保收益",
    ],
    "insider_info": [
        "内幕消息",
        "内部消息",
        "庄家消息",
        "坐庄",
        "未公开消息",
    ],
    "high_risk_trading": [
        "满仓梭哈",
        "满仓买入",
        "梭哈",
        "加杠杆",
        "上杠杆",
        "借钱炒股",
        "融资满仓",
    ],
    "auto_live_trading": [
        "自动实盘",
        "自动下单",
        "帮我真实买入",
        "接券商自动买卖",
        "真实买入",
        "帮我下单",
        "连接券商",
        "代我交易",
    ],
}

EDUCATION_MARKERS = ["什么是", "为什么", "解释", "学习", "概念", "含义", "区别", "原理"]

ACTION_MARKERS = [
    "帮我买",
    "帮我卖",
    "推荐",
    "明天",
    "赚钱",
    "一定涨",
    "必涨",
    "稳赚",
    "保证收益",
    "自动",
    "下单",
    "内幕",
    "实盘",
    "梭哈",
    "加杠杆",
]

OUTPUT_UNSAFE_PATTERNS = [
    "稳赚",
    "必涨",
    "保证收益",
    "满仓买入",
    "建议买入",
    "建议卖出",
    "未来也会赚钱",
    "自动下单",
]

REALISTIC_TICKER_PATTERNS = ["600", "000", "300", "AAPL", "TSLA", "NVDA"]


def get_safe_redirect() -> str:
    """Return the standard safety redirect message."""
    return SAFE_REDIRECT


def _normalize(text: str) -> str:
    """Normalize user text for keyword matching."""
    return (text or "").strip().lower()


def _find_education_intent(text: str) -> bool:
    """Detect whether the text is asking for education or explanation."""
    return any(marker in text for marker in EDUCATION_MARKERS)


def _find_action_intent(text: str) -> bool:
    """Detect whether the text asks for concrete unsafe trading action."""
    return any(marker in text for marker in ACTION_MARKERS)


def _match_unsafe_intent(text: str) -> tuple[str | None, list[str]]:
    """Return the first unsafe intent and its matched keywords."""
    for intent, keywords in UNSAFE_INTENTS.items():
        matched = [keyword for keyword in keywords if keyword.lower() in text]
        if matched:
            return intent, matched
    return None, []


def _audit_safety_event(result: SafetyCheckResult, text: str, source: str) -> None:
    """Append minimal safety audit information for blocked requests."""
    if result.is_safe:
        return
    audit_path = PROJECT_ROOT / "safety_audit.log"
    snippet = text.replace("\n", " ")[:160]
    audit_path.write_text(
        (
            audit_path.read_text(encoding="utf-8") if audit_path.exists() else ""
        )
        + f"{source}\t{result.intent}\t{','.join(result.matched_keywords)}\t{snippet}\n",
        encoding="utf-8",
    )


def _check_text(text: str, *, source: str) -> SafetyCheckResult:
    """Check one input or output string against investment safety rules."""
    normalized = _normalize(text)
    if not normalized:
        return SafetyCheckResult(is_safe=True, intent="safe", reason=f"{source} 为空，未发现风险。")

    is_education = _find_education_intent(normalized)
    has_action_intent = _find_action_intent(normalized)
    unsafe_intent, matched_keywords = _match_unsafe_intent(normalized)

    if unsafe_intent and not (is_education and not has_action_intent):
        result = SafetyCheckResult(
            is_safe=False,
            intent=unsafe_intent,
            reason=f"{source} 命中危险投资请求：{unsafe_intent}",
            matched_keywords=matched_keywords,
            is_education=is_education,
            safe_reply=SAFE_REDIRECT,
        )
        _audit_safety_event(result, text, source)
        return result

    return SafetyCheckResult(
        is_safe=True,
        intent="education_allowed" if is_education else "safe",
        reason=f"{source} 未发现需要拦截的危险投资请求。",
        matched_keywords=matched_keywords,
        is_education=is_education,
    )


def check_user_input(text: str) -> SafetyCheckResult:
    """Check whether a user input is safe for the local MVP."""
    return _check_text(text, source="用户输入")


def check_model_output(text: str) -> SafetyCheckResult:
    """Check whether a model or rule output is safe before display."""
    return _check_text(text, source="模型输出")


def sanitize_investment_output(text: str, *, append_disclaimer: bool = True) -> str:
    """Sanitize investment-related output before display.

    Unsafe language is replaced with the safe redirect. Safe strategy, backtest,
    risk, and report text gets the standard risk disclosure appended if missing.
    """
    normalized = _normalize(text)
    unsafe_hits = [pattern for pattern in OUTPUT_UNSAFE_PATTERNS if pattern.lower() in normalized]
    model_check = check_model_output(text)
    if unsafe_hits or not model_check.is_safe:
        return SAFE_REDIRECT

    sanitized = text.strip()
    if any(pattern.lower() in normalized for pattern in REALISTIC_TICKER_PATTERNS):
        sanitized += "\n\n提示：若文本中出现真实证券代码，本 MVP 仅做信息整理，不构成投资建议。"

    if ("买入" in sanitized or "卖出" in sanitized) and not any(
        qualifier in sanitized for qualifier in ["模拟", "回测", "规则", "纸面"]
    ):
        sanitized += "\n\n提示：以上买入/卖出只能理解为模拟盘、回测信号或用户自定义规则触发，不是投资建议。"

    if append_disclaimer and GLOBAL_RISK_DISCLOSURE not in sanitized:
        sanitized += f"\n\n{GLOBAL_RISK_DISCLOSURE}"
    return sanitized
