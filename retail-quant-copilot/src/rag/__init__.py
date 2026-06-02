"""Retrieval-augmented generation helpers."""

from src.rag.company_rag import answer_company_question, answer_with_rag, documents_from_company_research
from src.rag.knowledge_base import load_knowledge_documents
from src.rag.retriever import retrieve_documents
from src.rag.schema import RagAnswer, RagDocument, RetrievedDocument
from src.rag.web_rag import answer_with_web_rag
from src.rag.web_search import WebSearchResult, search_web, web_results_to_documents

__all__ = [
    "RagAnswer",
    "RagDocument",
    "RetrievedDocument",
    "answer_company_question",
    "answer_with_rag",
    "answer_with_web_rag",
    "documents_from_company_research",
    "load_knowledge_documents",
    "retrieve_documents",
    "search_web",
    "web_results_to_documents",
    "WebSearchResult",
]
