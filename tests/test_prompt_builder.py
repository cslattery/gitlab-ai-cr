"""Tests for prompt construction and marker helpers."""

from __future__ import annotations

from gitlab_ai_cr.prompt_builder import (
    assemble_user_prompt,
    build_previous_threads_context,
    extract_issue_id,
    is_ai_thread,
    load_system_prompt,
    truncate_diff,
)


def test_extract_issue_id() -> None:
    body = "foo\n<!-- ai-cr-issue-id: null-deref-handler-13 -->\nbar"
    assert extract_issue_id(body) == "null-deref-handler-13"
    assert extract_issue_id("no marker here") is None


def test_is_ai_thread() -> None:
    assert is_ai_thread("<!-- ai-cr-issue-id: foo-bar --> something")
    assert not is_ai_thread("ordinary human comment about the code")


def test_build_previous_threads_context() -> None:
    tracked = {
        "sql-injection-42": {"title": "SQLi in search", "resolved": False},
        "missing-auth-7": {
            "title": "No authz check",
            "resolved": True,
            "last_human_note": "We added a decorator",
        },
    }
    ctx = build_previous_threads_context(tracked)
    assert "sql-injection-42" in ctx
    assert "We added a decorator" in ctx


def test_truncate_diff_keeps_head_and_tail() -> None:
    big = "HEAD" + ("x" * 1000) + "TAIL"
    out = truncate_diff(big, max_chars=100)
    assert out.startswith("HEAD")
    assert "TAIL" in out
    assert "truncated" in out


def test_assemble_user_prompt_contains_key_sections() -> None:
    p = assemble_user_prompt(
        mr_title="Add search",
        mr_desc="New endpoint",
        diff="diff --git ...",
        previous_threads="Previous: id=foo-1 still open",
        human_comments="Alice: looks good to me",
    )
    assert "Add search" in p
    assert "Previous: id=foo-1" in p
    assert "Alice: looks good" in p
    assert "Output ONLY" in p or "JSON" in p


def test_load_system_prompt_finds_packaged() -> None:
    txt = load_system_prompt(None)
    assert "expert senior software engineer" in txt.lower()
    assert "ai-cr-issue-id" in txt
