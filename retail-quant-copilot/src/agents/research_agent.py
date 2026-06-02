"""Local public-information research helper for demo news."""

from __future__ import annotations

from src.data_layer.news_data import summarize_news
from src.llm.safety_guard import check_user_input, get_safe_redirect


def summarize_public_information(query: str) -> str:
    """Summarize matching local demo news without investment advice."""
    safety = check_user_input(query)
    if not safety.is_safe:
        return safety.safe_reply or get_safe_redirect()
    return summarize_news(keyword=query)
