"""Basic tests for GitLabClient (marker logic + position building) using mocks."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from gitlab_ai_cr.config import get_settings
from gitlab_ai_cr.gitlab_client import AI_ISSUE_MARKER_RE, GitLabClient


def test_marker_regex() -> None:
    assert AI_ISSUE_MARKER_RE.search("<!-- ai-cr-issue-id: foo-bar-99 -->")
    m = AI_ISSUE_MARKER_RE.search("text <!--  ai-cr-issue-id:  xss-handler-3  --> more")
    assert m and m.group(1) == "xss-handler-3"


def test_fetch_mr_context_parses_tracked_and_human(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings({"gitlab_token": "dummy"})
    client = GitLabClient(settings)

    fake_discs = [
        # Our thread
        MagicMock(
            attributes={
                "notes": [
                    {
                        "system": False,
                        "body": "<!-- ai-cr-issue-id: sql-77 -->\n**HIGH** sql injection",
                        "author": {"username": "ai-cr-bot"},
                    }
                ],
                "resolved": False,
            }
        ),
        # Human comment
        MagicMock(
            attributes={
                "notes": [
                    {
                        "system": False,
                        "body": "I think we should use the query builder here.",
                        "author": {"username": "alice"},
                    }
                ]
            }
        ),
    ]

    fake_mr = MagicMock()
    fake_mr.discussions.list.return_value = fake_discs

    # Patch get_mr
    monkeypatch.setattr(client, "get_mr", lambda pid, iid: fake_mr)

    mr, discs, tracked, humans = client.fetch_mr_context("g/p", 123)

    assert len(discs) == 2
    assert "sql-77" in tracked
    assert "alice" in humans
    assert "query builder" in humans


def test_build_position_uses_diff_refs() -> None:
    settings = get_settings({"gitlab_token": "dummy"})
    client = GitLabClient(settings)

    fake_mr = MagicMock()
    fake_mr.diff_refs = {
        "base_sha": "aaa",
        "head_sha": "bbb",
        "start_sha": "ccc",
    }

    pos = client.build_position_for_issue(fake_mr, "app/foo.py", 42)
    assert pos is not None
    assert pos["new_path"] == "app/foo.py"
    assert pos["new_line"] == 42
    assert pos["base_sha"] == "aaa"
