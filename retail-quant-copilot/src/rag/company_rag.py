"""RAG helpers for company research and user questions."""

from __future__ import annotations

from typing import Any

from src.llm.client import generate_response, has_configured_llm
from src.llm.safety_guard import check_user_input, sanitize_investment_output
from src.rag.knowledge_base import load_knowledge_documents
from src.rag.retriever import retrieve_documents
from src.rag.schema import RagAnswer, RagDocument, RetrievedDocument
from src.research.company_analysis import CompanyResearchResult, build_company_research


def _has_value(value: Any) -> bool:
    """Return whether a value should be included in retrieval text."""
    if value is None:
        return False
    text = str(value).strip()
    return text not in {"", "nan", "NaN", "None", "<NA>"}


def _json_text(value: Any) -> str:
    """Convert small structured values into readable retrieval text."""
    if isinstance(value, dict):
        return "；".join(f"{key}: {_json_text(item)}" for key, item in value.items() if _has_value(item))
    if isinstance(value, list):
        return "；".join(_json_text(item) for item in value[:12])
    return str(value)


def _row_to_text(row: dict[str, Any]) -> str:
    return "；".join(f"{key}: {_json_text(value)}" for key, value in row.items() if _has_value(value))


def documents_from_company_research(result: CompanyResearchResult) -> list[RagDocument]:
    """Convert a structured company research result into retrievable documents."""
    base = {
        "symbol": result.symbol,
        "as_of_date": result.as_of_date,
        "source": "company_research_pipeline",
        "metadata": {"company": result.name, "industry": result.industry},
    }
    sections = [
        ("business", "业务画像", result.business_summary),
        ("financial", "财务观察", result.financial_summary),
        ("valuation", "估值观察", result.valuation_summary),
        ("industry", "行业和同业", result.industry_summary),
        ("history", "历史行情", result.historical_summary),
        ("news", "新闻摘要", result.news_summary),
        ("announcement", "公告摘要", result.announcement_summary),
        ("executive", "核心结论", "；".join(result.executive_summary)),
        ("risks", "风险线索", "；".join(result.risks)),
        ("review", "人工复核清单", "；".join(result.review_checklist)),
        ("scorecard", "研究仪表盘", _json_text(result.scorecard)),
        ("valuation-data", "估值数据", _json_text(result.valuation)),
        ("financial-data", "财务快照", _json_text(result.financial_snapshot)),
        ("peer-data", "同业位置", _json_text(result.peer_comparison)),
    ]
    documents: list[RagDocument] = []
    for category, title, content in sections:
        if str(content).strip():
            documents.append(
                RagDocument(
                    doc_id=f"company:{result.symbol}:{category}",
                    title=f"{result.name or result.symbol} - {title}",
                    content=str(content),
                    category=f"company_{category}",
                    **base,
                )
            )

    for index, row in enumerate(result.evidence_matrix[:12], start=1):
        documents.append(
            RagDocument(
                doc_id=f"company:{result.symbol}:evidence:{index}",
                title=f"{result.name or result.symbol} - 证据矩阵 {index}",
                content=_row_to_text(row),
                category="company_evidence",
                **base,
            )
        )

    for table_name in ("news", "announcements", "peers", "financials"):
        for index, row in enumerate(result.tables.get(table_name, [])[:10], start=1):
            documents.append(
                RagDocument(
                    doc_id=f"company:{result.symbol}:{table_name}:{index}",
                    title=f"{result.name or result.symbol} - {table_name} {index}",
                    content=_row_to_text(row),
                    category=f"company_{table_name}",
                    **base,
                )
            )
    return documents


def _context_from_documents(documents: list[RetrievedDocument]) -> str:
    lines: list[str] = []
    for index, document in enumerate(documents, start=1):
        source = document.source
        date = f"，日期：{document.as_of_date}" if document.as_of_date else ""
        lines.append(
            f"[{index}] {document.title}（来源：{source}{date}，相关度：{document.score}）\n"
            f"{document.content[:1200]}"
        )
    return "\n\n".join(lines)


def _local_rag_answer(question: str, documents: list[RetrievedDocument]) -> str:
    if not documents:
        return (
            "暂时没有检索到足够相关的知识或公司证据。建议先刷新公司研究数据，或补充公告、年报、新闻和同业数据后再问。"
        )
    evidence_lines = [
        f"- {document.title}：{document.content[:180]}{'...' if len(document.content) > 180 else ''}"
        for document in documents[:5]
    ]
    return sanitize_investment_output(
        "基于本地 RAG 检索，先给出可复核摘要：\n\n"
        + "\n".join(evidence_lines)
        + "\n\n注意：以上是公开信息和本地知识库的整理，不是买卖建议；结论需要继续核对原始公告、年报和授权数据源。"
    )


def answer_with_rag(
    question: str,
    *,
    documents: list[RagDocument] | None = None,
    top_k: int = 8,
    prefer_llm: bool = True,
    symbol: str | None = None,
) -> RagAnswer:
    """Answer a question with retrieved context and optional DeepSeek synthesis."""
    safety = check_user_input(question)
    if not safety.is_safe:
        return RagAnswer(question=question, answer=safety.safe_reply or safety.reason, warnings=[safety.reason])

    corpus = documents or load_knowledge_documents()
    retrieved = retrieve_documents(question, corpus, top_k=top_k, symbol=symbol)
    if prefer_llm and has_configured_llm() and retrieved:
        context = _context_from_documents(retrieved)
        response = generate_response(
            question,
            prefer_llm=True,
            context=context,
            system_prompt=(
                "你是一个金融投研 RAG 助手。只允许基于检索上下文回答。"
                "回答必须包含：核心结论、证据来源、信息缺口、风险提示。"
                "不得给出个股买卖建议、收益承诺或涨跌预测。"
            ),
        )
        return RagAnswer(
            question=question,
            answer=response.answer,
            documents=retrieved,
            used_llm=response.payload is not None and response.payload.get("provider") == "DeepSeek",
            provider=str((response.payload or {}).get("provider", "local")),
            warnings=[] if (response.payload or {}).get("provider") == "DeepSeek" else ["DeepSeek 不可用，已使用本地兜底。"],
        )

    return RagAnswer(
        question=question,
        answer=_local_rag_answer(question, retrieved),
        documents=retrieved,
        used_llm=False,
        provider="local",
        warnings=[] if retrieved else ["未检索到高相关证据。"],
    )


def answer_company_question(
    symbol: str,
    question: str,
    *,
    refresh: bool = False,
    prefer_llm: bool = True,
    top_k: int = 10,
) -> RagAnswer:
    """Build company research context and answer a user question with RAG."""
    research = build_company_research(symbol, refresh=refresh)
    documents = load_knowledge_documents() + documents_from_company_research(research)
    full_question = f"{research.symbol} {research.name} {question}"
    answer = answer_with_rag(
        full_question,
        documents=documents,
        top_k=top_k,
        prefer_llm=prefer_llm,
        symbol=research.symbol,
    )
    if research.warnings:
        answer.warnings.extend(research.warnings)
    return answer
