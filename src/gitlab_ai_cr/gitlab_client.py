"""GitLab API client focused on MR data + discussion thread management with issue tracking."""

from __future__ import annotations

import re
from typing import Any

from gitlab_ai_cr.config import Settings

# Marker used for durable cross-run correlation of issues <-> threads
AI_ISSUE_MARKER_RE = re.compile(r"<!--\s*ai-cr-issue-id:\s*([a-z0-9-]+)\s*-->")


class GitLabClient:
    """Wrapper that knows how to fetch MR context and manage per-issue discussion threads."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._gl: Any = None

    def _get_gl(self) -> Any:
        if self._gl is not None:
            return self._gl
        try:
            import gitlab
        except ImportError as e:
            raise RuntimeError("python-gitlab is required.") from e

        if not self.settings.gitlab_token:
            raise RuntimeError("GITLAB_TOKEN is required to talk to GitLab API.")

        self._gl = gitlab.Gitlab(
            url=self.settings.gitlab_url,
            private_token=self.settings.gitlab_token,
            api_version="4",
        )
        return self._gl

    def get_mr(self, project_id: str, mr_iid: int) -> Any:
        gl = self._get_gl()
        project = gl.projects.get(project_id, lazy=False)
        return project.mergerequests.get(mr_iid)

    def fetch_mr_context(
        self, project_id: str, mr_iid: int
    ) -> tuple[Any, list[dict[str, Any]], dict[str, Any], str]:
        """Return (mr, discussions, tracked_issue_map, human_comments_text).

        tracked_issue_map: id -> {"discussion": obj, "root_body": str, "resolved": bool, ...}
        """
        mr = self.get_mr(project_id, mr_iid)

        # Fetch discussions (threads). python-gitlab returns managers; list() materializes.
        discussions = list(mr.discussions.list(all=True)) if hasattr(mr, "discussions") else []

        tracked: dict[str, dict[str, Any]] = {}
        human_notes: list[str] = []

        for disc in discussions:
            notes = disc.attributes.get("notes", []) if hasattr(disc, "attributes") else []
            if not notes:
                continue
            root = notes[0]
            if root.get("system"):
                continue

            body = root.get("body", "") or ""
            issue_id = self._extract_issue_id(body)

            author = root.get("author", {}) or {}
            author_name = author.get("username", "")

            # Heuristic: if it has our marker, it is one of ours (even if bot user name changes)
            if issue_id:
                tracked[issue_id] = {
                    "discussion": disc,
                    "root_body": body,
                    "resolved": bool(disc.attributes.get("resolved", False))
                    if hasattr(disc, "attributes")
                    else False,
                    "author": author_name,
                }
                continue

            # Otherwise treat as potential human comment (skip our own previous if no marker for some reason)
            # For v1 we collect everything non-system as "human comments" context for the prompt
            if not issue_id:
                short = (body or "")[:200].replace("\n", " ")
                human_notes.append(f"[{author_name}] {short}")

        human_text = "\n".join(human_notes[-30:])  # last N to keep prompt reasonable

        return mr, discussions, tracked, human_text

    def _extract_issue_id(self, body: str) -> str | None:
        m = AI_ISSUE_MARKER_RE.search(body or "")
        return m.group(1) if m else None

    def fetch_diff(self, mr: Any) -> str:
        """Return a unified diff string for the MR.

        Tries the convenient .diff URL first (includes full context and large files),
        falls back to the diffs API.
        """
        try:
            # python-gitlab MR has .diff_url or we construct
            base = getattr(mr, "web_url", None)
            if base:
                diff_url = base.rstrip("/") + ".diff"
                import requests  # type: ignore

                headers = {"PRIVATE-TOKEN": self.settings.gitlab_token or ""}
                resp = requests.get(diff_url, headers=headers, timeout=30)
                if resp.ok and resp.text.strip():
                    return resp.text
        except Exception:
            pass  # fall through to API

        # Fallback: use the diffs API (may be truncated for very large MRs)
        try:
            diffs = mr.diffs.list(all=True)
            parts: list[str] = []
            for d in diffs:
                # d has diff (the patch) or we can call d.diff
                patch = getattr(d, "diff", None) or (
                    d.attributes.get("diff") if hasattr(d, "attributes") else None
                )
                if patch:
                    parts.append(patch)
            return "\n".join(parts)
        except Exception as e:
            return f"# Failed to fetch diff via API: {e}\n# Provide --diff-file for local runs."

    def create_discussion(
        self,
        mr: Any,
        body: str,
        *,
        position: dict[str, Any] | None = None,
    ) -> Any:
        """Create a new discussion thread (optionally positioned inline)."""
        kwargs: dict[str, Any] = {"body": body}
        if position:
            kwargs["position"] = position
        return mr.discussions.create(kwargs)

    def append_note(self, discussion: Any, body: str) -> Any:
        """Add a reply note to an existing discussion thread."""
        return discussion.notes.create({"body": body})

    def resolve_discussion(self, discussion: Any) -> None:
        """Resolve a discussion thread."""
        discussion.resolved = True
        discussion.save()

    def build_position_for_issue(
        self, mr: Any, file: str, line: int | None
    ) -> dict[str, Any] | None:
        """Construct a position dict for inline discussion creation using current MR shas."""
        if not line:
            return None
        try:
            refs = getattr(mr, "diff_refs", {}) or {}
            # GitLab position requires base, head, start
            base = refs.get("base_sha") or refs.get("start_sha")
            head = refs.get("head_sha")
            start = refs.get("start_sha") or base
            if not (base and head and start):
                return None

            return {
                "base_sha": base,
                "head_sha": head,
                "start_sha": start,
                "position_type": "text",
                "new_path": file,
                "new_line": line,
                "old_path": file,
                "old_line": line,
            }
        except Exception:
            return None
