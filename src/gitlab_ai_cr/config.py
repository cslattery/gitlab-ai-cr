"""Configuration (pydantic-settings) for gitlab-ai-cr.

Populated from environment variables and CLI overrides.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration for the tool."""

    model_config = SettingsConfigDict(
        env_prefix="",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # GitLab
    gitlab_token: str | None = Field(None, alias="GITLAB_TOKEN")
    gitlab_url: str = Field("https://gitlab.com", alias="GITLAB_URL")
    project_id: str | None = Field(None, alias="CI_PROJECT_PATH")  # or numeric
    mr_iid: int | None = Field(None, alias="CI_MERGE_REQUEST_IID")

    # Vertex / Gemini
    vertex_project: str | None = Field(None, alias="VERTEX_PROJECT")
    vertex_location: str = Field("us-central1", alias="VERTEX_LOCATION")
    model_id: str = Field("gemini-2.5-flash", alias="MODEL_ID")
    gcp_sa_key_base64: str | None = Field(None, alias="GCP_SA_KEY_BASE64")

    # Behavior
    dry_run: bool = True
    post: bool = False
    max_issues: int = 12
    max_diff_chars: int = 120_000

    # Prompt overrides
    system_prompt_path: str | None = Field(None, alias="AI_CR_SYSTEM_PROMPT_PATH")

    # Local testing overrides (populated by CLI when --diff-file / --mr-desc-file used)
    local_diff: str | None = None
    local_mr_desc: str | None = None


def get_settings(overrides: dict[str, object] | None = None) -> Settings:
    """Load settings, applying CLI overrides (highest precedence)."""
    s = Settings()
    if overrides:
        for k, v in overrides.items():
            if v is not None:
                setattr(s, k, v)
    return s
