"""Schemas for local retrieval-augmented generation."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RagDocument(BaseModel):
    """One retrievable knowledge document."""

    doc_id: str
    title: str
    content: str
    source: str = "local"
    category: str = "general"
    symbol: str | None = None
    as_of_date: str | None = None
    url: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievedDocument(RagDocument):
    """A retrieved document with a relevance score."""

    score: float = 0.0


class RagAnswer(BaseModel):
    """Answer and evidence returned by the RAG layer."""

    question: str
    answer: str
    documents: list[RetrievedDocument] = Field(default_factory=list)
    used_llm: bool = False
    provider: str = "local"
    warnings: list[str] = Field(default_factory=list)
