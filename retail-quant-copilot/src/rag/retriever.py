"""Small dependency-free retriever for local RAG."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable

from src.rag.schema import RagDocument, RetrievedDocument


_WORD_RE = re.compile(r"[A-Za-z0-9_\.%+-]+")

_QUERY_EXPANSIONS = {
    "回测": ["历史模拟", "样本外", "未来函数", "滑点", "交易成本", "基准"],
    "策略": ["规则", "信号", "买入", "卖出", "仓位", "风控"],
    "公司": ["主营", "财务", "公告", "新闻", "同业", "估值"],
    "财务": ["ROE", "毛利率", "现金流", "资产负债率", "净利润", "营收"],
    "风险": ["回撤", "波动", "停牌", "涨跌停", "退市", "ST"],
    "估值": ["PE", "PB", "分位", "市值", "行业比较"],
    "公告": ["巨潮", "信披", "问询函", "减持", "处罚", "诉讼"],
    "语音": ["转文字", "音频", "录音"],
    "图片": ["OCR", "截图", "拍照", "识别"],
}


def tokenize(text: str) -> list[str]:
    """Tokenize mixed Chinese/English finance text for lightweight retrieval."""
    lowered = (text or "").lower()
    tokens = _WORD_RE.findall(lowered)
    cjk_chars = [ch for ch in lowered if "\u4e00" <= ch <= "\u9fff"]
    tokens.extend(cjk_chars)
    tokens.extend("".join(cjk_chars[index : index + 2]) for index in range(max(0, len(cjk_chars) - 1)))
    tokens.extend("".join(cjk_chars[index : index + 3]) for index in range(max(0, len(cjk_chars) - 2)))
    for keyword, expansions in _QUERY_EXPANSIONS.items():
        if keyword.lower() in lowered:
            for expansion in expansions:
                tokens.extend(tokenize(expansion) if expansion != text else [expansion.lower()])
    return [token for token in tokens if token.strip()]


def _document_text(document: RagDocument) -> str:
    return f"{document.title}\n{document.content}\n{document.source}\n{document.category}"


def retrieve_documents(
    query: str,
    documents: Iterable[RagDocument],
    *,
    top_k: int = 6,
    symbol: str | None = None,
    categories: set[str] | None = None,
) -> list[RetrievedDocument]:
    """Retrieve relevant documents with a BM25-like local scorer."""
    pool = [
        doc
        for doc in documents
        if (symbol is None or doc.symbol in {None, symbol})
        and (categories is None or doc.category in categories)
    ]
    if not pool:
        return []

    query_counts = Counter(tokenize(query))
    if not query_counts:
        return []

    doc_tokens = [tokenize(_document_text(doc)) for doc in pool]
    doc_freq: Counter[str] = Counter()
    for tokens in doc_tokens:
        doc_freq.update(set(tokens))
    avg_len = sum(len(tokens) for tokens in doc_tokens) / max(1, len(doc_tokens))

    scored: list[RetrievedDocument] = []
    total_docs = len(pool)
    for document, tokens in zip(pool, doc_tokens, strict=True):
        counts = Counter(tokens)
        length = max(1, len(tokens))
        score = 0.0
        for token, query_weight in query_counts.items():
            if token not in counts:
                continue
            idf = math.log(1 + (total_docs - doc_freq[token] + 0.5) / (doc_freq[token] + 0.5))
            term_frequency = counts[token]
            normalized_tf = (term_frequency * 2.2) / (term_frequency + 1.2 * (0.25 + 0.75 * length / avg_len))
            score += idf * normalized_tf * min(2, query_weight)
        if document.symbol and document.symbol in query:
            score += 1.5
        if score > 0:
            scored.append(
                RetrievedDocument(
                    **document.model_dump(),
                    score=round(float(score), 4),
                )
            )

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]
