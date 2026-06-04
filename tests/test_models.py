"""Tests for the Pydantic review models and example data."""

from __future__ import annotations

import json

import pytest

from gitlab_ai_cr.models import EXAMPLE_REVIEW, CodeReview, Issue, Severity


def test_example_review_roundtrips() -> None:
    review = CodeReview.model_validate(EXAMPLE_REVIEW)
    assert review.summary
    assert len(review.issues) >= 1
    dumped = review.model_dump()
    assert "id" in dumped["issues"][0]


def test_issue_id_must_be_kebab() -> None:
    with pytest.raises(Exception, match="pattern|validation"):  # pydantic validation error
        Issue(
            id="Bad ID With Spaces!",
            severity=Severity.MEDIUM,
            category="correctness",
            title="x",
            explanation="y" * 20,
            recommendation="z",
        )


def test_severity_enum_values() -> None:
    assert {s.value for s in Severity} == {"low", "medium", "high", "critical"}


def test_json_schema_is_usable_by_gemini() -> None:
    schema = CodeReview.model_json_schema()
    assert schema["type"] == "object"
    assert "issues" in schema["properties"]
    # The schema should be directly usable as response_json_schema
    text = json.dumps(schema)
    assert "type" in text
