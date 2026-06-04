"""Pydantic models for structured code review output and internal data."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Issue(BaseModel):
    """A single finding / issue to be turned into a GitLab discussion thread."""

    id: str = Field(
        ...,
        pattern=r"^[a-z0-9-]+$",
        description="Stable, LLM-chosen identifier used to correlate this issue to an existing discussion thread across re-runs. Use kebab-case, e.g. 'sql-injection-user-input-42'.",
    )
    severity: Severity
    category: str = Field(
        ..., description="security | correctness | performance | maintainability | other"
    )
    file: str | None = Field(None, description="Path relative to repo root, if file-specific.")
    start_line: int | None = None
    end_line: int | None = None
    title: str = Field(..., min_length=5, max_length=120)
    explanation: str = Field(..., min_length=10)
    recommendation: str = Field(..., min_length=5)
    confidence: float | None = Field(None, ge=0.0, le=1.0)


class CodeReview(BaseModel):
    """Top-level structured output from Gemini."""

    summary: str = Field(..., description="Concise overall assessment of the MR (2-6 sentences).")
    issues: list[Issue] = Field(default_factory=list)
    overall_risk: str | None = Field(
        None, description="low | medium | high | critical (or free text summary)"
    )


# Example of what the LLM is expected to return (used in prompts/docs)
EXAMPLE_REVIEW: dict[str, object] = {
    "summary": "The MR introduces a new auth endpoint. Two medium-severity issues were found around input validation and error handling.",
    "issues": [
        {
            "id": "sql-injection-user-query-87",
            "severity": "high",
            "category": "security",
            "file": "app/auth.py",
            "start_line": 142,
            "end_line": 145,
            "title": "Potential SQL injection via unsanitized user input",
            "explanation": "Raw concatenation of user-controlled 'q' into the SQL query without parameterization.",
            "recommendation": "Use SQLAlchemy text() with bindparams or an ORM query builder.",
            "confidence": 0.92,
        }
    ],
    "overall_risk": "medium",
}
