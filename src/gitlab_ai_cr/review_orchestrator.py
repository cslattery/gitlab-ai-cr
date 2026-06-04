"""Orchestrates a full review: fetch context, call Gemini, apply results as GitLab threads."""

from __future__ import annotations

from gitlab_ai_cr.config import Settings
from gitlab_ai_cr.gemini_client import GeminiClient
from gitlab_ai_cr.gitlab_client import GitLabClient
from gitlab_ai_cr.models import CodeReview, Issue  # Issue for type hint only
from gitlab_ai_cr.prompt_builder import (
    assemble_user_prompt,
    build_previous_threads_context,
)


class ReviewOrchestrator:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.gl = GitLabClient(settings)
        self.gemini = GeminiClient(settings)

    def run(self, *, post: bool = False, json_output: bool = False) -> CodeReview | None:
        """Execute one review cycle.

        Supports two modes:
        - Real: project_id + mr_iid present → use GitLab + Vertex
        - Local/test: --diff-file + --mr-desc-file (orchestrator still builds prompt but skips network calls unless post + creds)

        Returns the CodeReview when json_output=True, else None.
        """

        # Resolve identifiers (config already did some CI auto-populate)
        project_id = self.settings.project_id
        mr_iid = self.settings.mr_iid

        has_real_target = bool(project_id and mr_iid)
        local_mode = not has_real_target

        from gitlab_ai_cr.prompt_builder import load_system_prompt

        if local_mode:
            print("[orchestrator] Running in LOCAL / test mode (no GitLab MR).")
            mr_title = "Local test MR"
            mr_desc = (
                getattr(self.settings, "local_mr_desc", None)
                or "Local test MR description (no --mr-desc-file)."
            )
            diff = (
                getattr(self.settings, "local_diff", None)
                or "No diff supplied (use --diff-file for realistic local runs)."
            )
            previous = "No previous threads in local test mode."
            humans = "No human comments in local test mode."
        else:
            print(f"[orchestrator] Fetching MR {project_id}!{mr_iid} ...")
            mr, _discs, tracked, human_text = self.gl.fetch_mr_context(project_id, mr_iid)  # type: ignore[arg-type]
            mr_title = getattr(mr, "title", "Untitled MR")
            mr_desc = getattr(mr, "description", "") or ""
            diff = self.gl.fetch_diff(mr)
            previous = build_previous_threads_context(
                {
                    k: {"title": v.get("root_body", "")[:80], "resolved": v.get("resolved")}
                    for k, v in tracked.items()
                }
            )
            humans = human_text

        system = load_system_prompt(self.settings.system_prompt_path)
        user_prompt = assemble_user_prompt(mr_title, mr_desc, diff, previous, humans)
        full_prompt = f"{system}\n\n{user_prompt}"

        # In real runs we would call the model here.
        review: CodeReview
        if self.settings.vertex_project or has_real_target:
            print("[orchestrator] Calling Vertex Gemini for structured review...")
            review = self.gemini.generate_review(full_prompt)
        else:
            print(
                "[orchestrator] No VERTEX_PROJECT set — using canned example review for demo (set VERTEX_PROJECT + ADC or key to call real model even in --local)."
            )
            from gitlab_ai_cr.models import EXAMPLE_REVIEW

            review = CodeReview.model_validate(EXAMPLE_REVIEW)

        if json_output:
            return review

        if post and has_real_target:
            print("[orchestrator] POST mode: applying review as threads...")
            self._apply(review, project_id=project_id, mr_iid=mr_iid)  # type: ignore[arg-type]
        else:
            print(f"[orchestrator] Dry-run / preview. Would surface {len(review.issues)} issue(s).")
            for iss in review.issues:
                print(f"  - [{iss.severity}] {iss.id} :: {iss.title} ({iss.file}:{iss.start_line})")

        return None if not json_output else review

    def _read_file_or(self, default: str, _unused: str | None = None) -> str:
        # The CLI passes diff/mr files via settings? For now the orchestrator doesn't have direct
        # access; the CLI will be enhanced to pass file content in overrides later.
        # For scaffold this path is rarely hit.
        return default

    def _apply(self, review: CodeReview, *, project_id: str, mr_iid: int) -> None:
        """Real apply logic: map issues to threads, create new, append updates, resolve stale."""
        mr = self.gl.get_mr(project_id, mr_iid)
        _mr2, _discs, tracked, _humans = self.gl.fetch_mr_context(project_id, mr_iid)

        current_ids = {i.id for i in review.issues}

        # 1. Handle current issues (create or append)
        for issue in review.issues:
            body = self._format_issue_body(issue)
            if issue.id in tracked:
                disc = tracked[issue.id]["discussion"]
                print(f"  appending to existing thread for {issue.id}")
                self.gl.append_note(disc, f"**Re-review update**\n\n{body}")
            else:
                print(f"  creating NEW thread for {issue.id}")
                pos = self.gl.build_position_for_issue(mr, issue.file or "", issue.start_line or 0)
                root = f"<!-- ai-cr-issue-id: {issue.id} -->\n\n{body}"
                self.gl.create_discussion(mr, root, position=pos)

        # 2. Stale threads (present before, absent now)
        for iid, meta in tracked.items():
            if iid not in current_ids and not meta.get("resolved"):
                print(f"  resolving stale thread {iid}")
                disc = meta["discussion"]
                self.gl.append_note(
                    disc,
                    "Re-review: this issue no longer appears in the current diff or review. "
                    "It may have been fixed, refactored away, or was a false positive.\n\n"
                    "Resolving this thread.",
                )
                self.gl.resolve_discussion(disc)

    def _format_issue_body(self, issue: Issue) -> str:
        """Turn an Issue into the markdown that goes into a thread root or update note."""
        loc = (
            f"{issue.file}:{issue.start_line}"
            if issue.file and issue.start_line
            else (issue.file or "general")
        )
        return (
            f"**{issue.severity.upper()}** · {issue.category} · `{loc}`\n\n"
            f"### {issue.title}\n\n"
            f"{issue.explanation}\n\n"
            f"**Recommendation:** {issue.recommendation}\n"
        )
