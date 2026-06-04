"""Vertex AI Gemini client wrapper with structured JSON output support."""

from __future__ import annotations

import time
from typing import Any

from gitlab_ai_cr.config import Settings
from gitlab_ai_cr.models import CodeReview


class GeminiClient:
    """Thin wrapper around google-genai for Vertex structured reviews."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: Any = None
        self._types: Any = None

    def _ensure_client(self) -> Any:
        if self._client is not None:
            return self._client

        try:
            from google import genai
            from google.genai import types as genai_types
        except ImportError as e:
            raise RuntimeError(
                "google-genai is required. `pip install google-genai` (or the [dev] extra in this project)."
            ) from e

        project = self.settings.vertex_project
        location = self.settings.vertex_location

        self._client = genai.Client(
            vertexai=True,
            project=project,
            location=location,
        )
        self._types = genai_types
        return self._client

    def generate_review(self, prompt: str, *, max_retries: int = 2) -> CodeReview:
        """Call Gemini (Vertex) and return a validated CodeReview using structured output.

        The prompt should instruct JSON-only output; we also pass response_json_schema for enforcement.
        """
        client = self._ensure_client()
        types = self._types

        last_err: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self.settings.model_id,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_json_schema=CodeReview.model_json_schema(),
                        temperature=0.15,
                        max_output_tokens=8192,
                    ),
                )

                if getattr(response, "parsed", None) is not None:
                    return CodeReview.model_validate(response.parsed)

                # Fallback
                text = (response.text or "{}").strip()
                import json

                data = json.loads(text)
                return CodeReview.model_validate(data)

            except Exception as e:  # broad to catch rate limits, transient, parse issues etc.
                last_err = e
                if attempt < max_retries:
                    sleep_s = 1.5 * (attempt + 1)
                    print(
                        f"[gemini] transient error (attempt {attempt + 1}), retrying in {sleep_s}s: {e}"
                    )
                    time.sleep(sleep_s)
                else:
                    break

        raise RuntimeError(
            f"Gemini structured review failed after retries: {last_err}"
        ) from last_err
