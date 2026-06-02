"""Web-augmented RAG answers."""

from __future__ import annotations

from src.llm.client import generate_response, has_configured_llm
from src.llm.safety_guard import check_user_input, sanitize_investment_output
from src.rag.knowledge_base import load_knowledge_documents
from src.rag.retriever import retrieve_documents
from src.rag.schema import RagAnswer, RagDocument, RetrievedDocument
from src.rag.web_search import WebSearchError, search_web, web_results_to_documents


def _context_from_documents(documents: list[RetrievedDocument]) -> str:
    """Format retrieved documents as citation-ready context."""
    chunks: list[str] = []
    for index, document in enumerate(documents, start=1):
        url = f"\nURL: {document.url}" if document.url else ""
        chunks.append(
            f"[{index}] {document.title}\n"
            f"来源: {document.source}\n"
            f"类别: {document.category}{url}\n"
            f"内容: {document.content[:1300]}"
        )
    return "\n\n".join(chunks)


def _local_web_answer(question: str, documents: list[RetrievedDocument]) -> str:
    """Return a citation-style local answer when LLM is unavailable."""
    if not documents:
        return "现场网页搜索没有拿到可用证据，已无法形成网页增强回答。可以稍后重试，或只使用本地 RAG。"
    lines = ["基于现场网页搜索和本地知识库，先给出可复核摘要："]
    for index, document in enumerate(documents[:6], start=1):
        url = f"（{document.url}）" if document.url else ""
        lines.append(
            f"{index}. {document.title}{url}\n"
            f"   {document.content[:220]}{'...' if len(document.content) > 220 else ''}"
        )
    lines.append("注意：网页搜索结果可能不完整或有时效差异，正式判断仍应打开原文、公告和年报核验。")
    return sanitize_investment_output("\n\n".join(lines))


def answer_with_web_rag(
    question: str,
    *,
    local_documents: list[RagDocument] | None = None,
    top_k: int = 8,
    max_web_results: int = 6,
    prefer_llm: bool = True,
    domains: list[str] | None = None,
) -> RagAnswer:
    """Answer a question using live web search plus local RAG documents."""
    safety = check_user_input(question)
    if not safety.is_safe:
        return RagAnswer(question=question, answer=safety.safe_reply or safety.reason, warnings=[safety.reason])

    warnings: list[str] = []
    try:
        web_documents = web_results_to_documents(
            search_web(question, max_results=max_web_results, domains=domains)
        )
    except WebSearchError as exc:
        web_documents = []
        warnings.append(str(exc))

    corpus = (local_documents or load_knowledge_documents()) + web_documents
    retrieved = retrieve_documents(question, corpus, top_k=top_k)
    if prefer_llm and has_configured_llm() and retrieved:
        response = generate_response(
            question,
            prefer_llm=True,
            context=_context_from_documents(retrieved),
            system_prompt=(
                "你是一个带网页检索能力的金融投研 RAG 助手。只能基于上下文和网页证据回答。"
                "回答必须包含：核心结论、网页/本地证据、信息缺口、风险提示。"
                "不得给出买卖建议、收益承诺、涨跌预测或真实交易指令。"
            ),
        )
        provider = str((response.payload or {}).get("provider", "local"))
        if provider != "DeepSeek":
            warnings.append("DeepSeek 不可用，已使用本地兜底。")
        return RagAnswer(
            question=question,
            answer=response.answer,
            documents=retrieved,
            used_llm=provider == "DeepSeek",
            provider=f"{provider}+web" if web_documents else provider,
            warnings=warnings,
        )

    return RagAnswer(
        question=question,
        answer=_local_web_answer(question, retrieved),
        documents=retrieved,
        used_llm=False,
        provider="local+web" if web_documents else "local",
        warnings=warnings or ([] if retrieved else ["未检索到高相关网页证据。"]),
    )
