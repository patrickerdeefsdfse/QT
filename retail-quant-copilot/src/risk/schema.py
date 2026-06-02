"""Risk diagnostic schema."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class RiskDiagnostic(BaseModel):
    """One risk diagnostic shown to users."""

    level: Literal["low", "medium", "high"]
    title: str
    message: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    suggestion: str | None = None


def diagnostic_to_dict(diagnostic: RiskDiagnostic) -> dict[str, Any]:
    """Return a dict for Pydantic v1 and v2 models."""
    return diagnostic.model_dump() if hasattr(diagnostic, "model_dump") else diagnostic.dict()
