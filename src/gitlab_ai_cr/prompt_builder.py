"""Prompt construction helpers: previous thread context, diff truncation, full user prompt assembly."""

from __future__ import annotations

from pathlib import Path


def extract_issue_id(body: str) -> str | None:
    """Return the ai-cr-issue-id if present in a note body."""
    import re

    m = re.search(r"<!--\s*ai-cr-issue-id:\s*([a-z0-9-]+)\s*-->", body)
    return m.group(1) if m else None


def is_ai_thread(root_note_body: str) -> bool:
    """Heuristic to decide if a discussion was created by us."""
    return bool(extract_issue_id(root_note_body)) or "ai-cr-issue-id" in root_note_body.lower()


def build_previous_threads_context(tracked: dict[str, dict[str, str]]) -> str:
    """Format the list of prior issues/threads for inclusion in the LLM prompt.

    tracked: mapping of issue_id -> {"title": , "summary": , "last_human_note": , "resolved": "false"}
    """
    if not tracked:
        return "No previous AI review threads found on this MR."

    lines = ["Previous AI review issues still under discussion or recently posted:"]
    for iid, meta in tracked.items():
        lines.append(
            f"- id={iid} title={meta.get('title', '?')} resolved={meta.get('resolved', False)}"
        )
        if meta.get("last_human_note"):
            lines.append(f"  last human reply excerpt: {meta['last_human_note'][:300]}")
    return "\n".join(lines)


def truncate_diff(diff: str, max_chars: int = 120_000) -> str:
    """Keep the most important parts of a potentially huge diff.

    Strategy (v1): keep full file headers + first N lines of each hunk.
    """
    if len(diff) <= max_chars:
        return diff

    # Very naive first implementation — good enough for scaffold.
    # A better version will be added in prompt_builder real impl.
    head = diff[: max_chars // 2]
    tail = diff[-max_chars // 4 :]
    return (
        head + "\n\n... [diff truncated for token limits; only showing head + tail] ...\n\n" + tail
    )


def assemble_user_prompt(
    mr_title: str,
    mr_desc: str,
    diff: str,
    previous_threads: str,
    human_comments: str,
) -> str:
    """Build the complete user message sent to Gemini (system instructions live in the prompt file)."""
    diff = truncate_diff(diff)
    return f"""Merge Request: {mr_title}

Description:
{mr_desc or "(no description provided)"}

Current diff (unified):
```diff
{diff}
```

{previous_threads}

Recent human comments on the MR (non-AI):
{human_comments or "(none)"}

Task:
You are performing a code review. Analyze the diff in light of the MR description and any previous review threads + human feedback shown above.

Respond ONLY with a single valid JSON object that matches the CodeReview schema exactly (no markdown fences, no extra text before or after).
Use the exact `id` values from the "Previous AI review issues" section for any issues that are still relevant (update title/explanation/recommendation if the code or discussion changed the situation).
Do not re-surface issues that have been addressed or that no longer appear in the current diff.
If an issue is borderline, include it with a lower confidence rather than omitting it.

Output the JSON now.
"""


def load_system_prompt(path: str | None = None) -> str:
    """Load the reviewer system instructions.

    Falls back to the packaged src/gitlab_ai_cr/prompts/review_system.txt.
    """
    if path:
        return Path(path).read_text(encoding="utf-8")

    # packaged — __file__ is .../gitlab_ai_cr/prompt_builder.py
    pkg_dir = Path(__file__).resolve().parent
    default = pkg_dir / "prompts" / "review_system.txt"
    if default.exists():
        return default.read_text(encoding="utf-8")

    # last resort inline
    return "You are a code reviewer. Output JSON only per the schema in the user message."
