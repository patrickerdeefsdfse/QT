from src.agents.investment_copilot_agent import (
    build_agent_plan,
    extract_a_share_symbol,
    run_investment_copilot,
)
from src.agents.router_agent import classify_intent
from src.rag.company_rag import answer_with_rag
from src.rag.knowledge_base import load_knowledge_documents
from src.rag.retriever import retrieve_documents


def test_retrieve_documents_finds_relevant_knowledge():
    documents = load_knowledge_documents(extra_paths=[])

    results = retrieve_documents("最大回撤 为什么回测收益高也有风险", documents, top_k=3)

    assert results
    assert any("回撤" in item.title or "回测" in item.title for item in results)


def test_load_knowledge_documents_includes_extended_product_corpus():
    documents = load_knowledge_documents()

    ids = {document.doc_id for document in documents}

    assert "backtest-credibility-checklist" in ids
    assert "retail-user-strategy-intake" in ids


def test_answer_with_rag_returns_evidence_without_llm():
    answer = answer_with_rag("ROE 和盈利质量有什么关系？", prefer_llm=False)

    assert answer.answer
    assert answer.documents
    assert answer.provider == "local"
    assert not answer.used_llm


def test_extract_a_share_symbol_handles_prefixes():
    assert extract_a_share_symbol("帮我分析 sz002851") == "002851"


def test_copilot_routes_general_question_to_rag():
    result = run_investment_copilot("什么是资产负债率？", prefer_llm=False)

    assert result.answer
    assert result.retrieved_documents
    assert result.provider == "local"
    assert result.plan.target == "knowledge_rag"
    assert result.payload["quality_gate"]["score"] >= 80
    assert any(step.name == "质量复核" for step in result.steps)


def test_agent_plan_uses_web_for_fresh_requests():
    route = classify_intent("搜索一下最近的监管处罚新闻")

    plan = build_agent_plan("搜索一下最近的监管处罚新闻", route, allow_web=True)

    assert plan.target == "web_rag"
    assert "web_rag" in plan.tools
    assert plan.use_web
