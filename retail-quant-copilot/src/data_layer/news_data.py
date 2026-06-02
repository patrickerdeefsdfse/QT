"""Demo news search and summary helpers."""

from __future__ import annotations

import pandas as pd

from src.data_layer.loaders import load_news


def search_news(keyword: str | None = None, symbol: str | None = None) -> pd.DataFrame:
    """Search local demo news by keyword and/or symbol."""
    news = load_news().sort_values("date", ascending=False)
    if symbol:
        news = news[news["symbol"].str.lower() == symbol.lower()]
    if keyword:
        normalized = keyword.lower()
        mask = news["title"].str.lower().str.contains(normalized, na=False) | news[
            "content"
        ].str.lower().str.contains(normalized, na=False)
        news = news[mask]
    return news.reset_index(drop=True)


def summarize_news(keyword: str | None = None, symbol: str | None = None, limit: int = 5) -> str:
    """Summarize matching demo news in a safe, non-advisory way."""
    rows = search_news(keyword=keyword, symbol=symbol).head(limit)
    if rows.empty:
        return "没有在本地 demo 新闻中找到匹配内容。"
    lines = [
        f"- {row.date.date().isoformat()} {row.symbol}: {row.title}"
        for row in rows.itertuples(index=False)
    ]
    return "以下为本地 demo 新闻摘要，仅用于功能演示，不构成投资建议：\n" + "\n".join(lines)
