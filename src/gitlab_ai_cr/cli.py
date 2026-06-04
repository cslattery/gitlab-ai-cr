"""CLI entrypoint for gitlab-ai-cr."""

from __future__ import annotations

import sys
from pathlib import Path

import click

from gitlab_ai_cr import __version__
from gitlab_ai_cr.config import get_settings
from gitlab_ai_cr.review_orchestrator import ReviewOrchestrator


@click.group()
@click.version_option(version=__version__, prog_name="gitlab-ai-cr")
def main() -> None:
    """GitLab AI Code Review using Gemini on Vertex AI.

    Posts structured JSON reviews as tracked per-issue discussion threads.
    """
    pass


@main.command("review")
@click.option(
    "--post", is_flag=True, default=False, help="Actually post to the MR (default: dry-run)."
)
@click.option("--dry-run", "dry_run", is_flag=True, default=True, help="Preview only (default).")
@click.option(
    "--json",
    "json_output",
    is_flag=True,
    help="Emit review JSON to stdout instead of (or in addition to) posting.",
)
@click.option(
    "--auto-detect-ci",
    is_flag=True,
    default=False,
    help="Auto-detect MR/project from GitLab CI variables.",
)
@click.option(
    "--project-id",
    type=str,
    default=None,
    help="GitLab project path or ID (e.g. group/proj or 123).",
)
@click.option("--mr-iid", type=int, default=None, help="Merge request IID.")
@click.option("--gitlab-url", type=str, default=None, envvar="GITLAB_URL", help="GitLab base URL.")
@click.option(
    "--diff-file",
    type=click.Path(exists=True),
    default=None,
    help="Path to unified diff file (for local testing).",
)
@click.option(
    "--mr-desc-file",
    type=click.Path(exists=True),
    default=None,
    help="Path to MR description text (local testing).",
)
def review(
    post: bool,
    dry_run: bool,
    json_output: bool,
    auto_detect_ci: bool,
    project_id: str | None,
    mr_iid: int | None,
    gitlab_url: str | None,
    diff_file: str | None,
    mr_desc_file: str | None,
) -> None:
    """Run an AI code review for a GitLab merge request and (optionally) post results as threads."""
    if post:
        dry_run = False

    click.echo(f"gitlab-ai-cr {__version__} — review command (scaffold)")
    click.echo(f"  post={post} dry_run={dry_run} json={json_output}")
    click.echo(f"  auto_detect_ci={auto_detect_ci} project_id={project_id} mr_iid={mr_iid}")
    click.echo(f"  gitlab_url={gitlab_url} diff_file={diff_file} mr_desc_file={mr_desc_file}")
    click.echo("")
    click.echo("Scaffold complete. Real implementation coming in subsequent steps.")
    click.echo("For now this is a no-op placeholder that will be replaced.")

    if not (auto_detect_ci or (project_id and mr_iid) or (diff_file and mr_desc_file)):
        click.echo(
            "Hint: use --auto-detect-ci in GitLab CI or provide --project-id + --mr-iid", err=True
        )
        sys.exit(2)

    overrides: dict[str, object] = {
        "project_id": project_id,
        "mr_iid": mr_iid,
        "gitlab_url": gitlab_url,
        "post": post,
        "dry_run": dry_run,
    }

    # For local testing, pre-load file content so orchestrator/prompt builder can use it
    if diff_file:
        overrides["local_diff"] = Path(diff_file).read_text(encoding="utf-8", errors="ignore")
    if mr_desc_file:
        overrides["local_mr_desc"] = Path(mr_desc_file).read_text(encoding="utf-8", errors="ignore")

    settings = get_settings(overrides)

    orchestrator = ReviewOrchestrator(settings)
    review = orchestrator.run(post=post, json_output=json_output)

    if json_output and review is not None:
        import json

        click.echo(json.dumps(review.model_dump(), indent=2))
    else:
        click.echo("Review finished (scaffold orchestrator produced no real output yet).")
