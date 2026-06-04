# gitlab-ai-cr

AI code review bot for **GitLab** Merge Requests.

- Sends MR description + diff + prior comments to **Gemini on Vertex AI (GCP)**.
- LLM returns **structured JSON**.
- The tool turns each finding into a **GitLab discussion thread** (inline when possible).
- **Stable tracking**: each issue gets a durable `id` embedded as `<!-- ai-cr-issue-id: ... -->`.
  On re-runs the tool appends updates to the *same* thread, acknowledges human replies, and resolves threads whose issues are no longer present.

Designed to be triggered from GitLab CI (on MR creation + manual re-run support).

## Quick start (in a project that wants reviews)

1. Build or pull an image containing this tool (see below).
2. Add a job like this to your `.gitlab-ci.yml`:

```yaml
ai-review:
  stage: review
  image: $CI_REGISTRY_IMAGE/ai-cr:latest   # or your published image
  rules:
    - if: $CI_MERGE_REQUEST_EVENT_TYPE == "opened"
    - when: manual
  variables:
    GITLAB_TOKEN: $AI_CR_BOT_TOKEN          # masked PAT / project token with api scope
    VERTEX_PROJECT: "my-gcp-project"
    VERTEX_LOCATION: "us-central1"
    MODEL_ID: "gemini-2.5-flash"
  script:
    - gitlab-ai-cr review --auto-detect-ci --post
  allow_failure: true
```

3. Create a bot user / Access Token and store it as `AI_CR_BOT_TOKEN` (masked, protected).

4. Configure Vertex AI access (see **Authentication**).

Run the job manually from an existing MR to test re-runs and the tracking behavior.

## How thread tracking works (the key feature)

- On first review the LLM emits issues with stable ids (e.g. `sql-injection-q-param-42`).
- The tool creates one discussion thread **per issue**, prefixing the root note with `<!-- ai-cr-issue-id: sql-injection-q-param-42 -->`.
- On a later run:
  - The tool fetches **all** discussions.
  - It extracts the ids from the root notes.
  - It builds a "previous threads" section for the prompt (including human reply excerpts and resolved state).
  - The LLM is instructed to **reuse exact ids** for still-relevant issues and to omit fixed ones.
  - The tool then:
    - Appends a new note inside matching threads (with "Re-review update").
    - Creates fresh threads for brand new issues.
    - For threads whose ids are no longer in the LLM output: appends a "no longer detected" note and resolves the thread.

This gives you a clean, auditable history per finding while avoiding comment spam.

## Local / dry-run usage (great for prompt development)

```bash
# After `pip install -e .` or inside the container
gitlab-ai-cr review \
  --diff-file examples/sample.diff \
  --mr-desc-file examples/sample-mr-desc.txt \
  --json
```

Set `VERTEX_PROJECT` + Application Default Credentials and the tool will call the real model even for local files.

## Authentication (Vertex AI)

### Recommended: Workload Identity Federation (OIDC) – no long-lived keys

- Create a Workload Identity Pool + provider in your GCP project that trusts GitLab (instance or project).
- In the review job declare an `id_token` with the correct audience.
- In `before_script` (or a custom wrapper) turn the GitLab ID token into short-lived GCP credentials and make them available as ADC (`GOOGLE_APPLICATION_CREDENTIALS` or ambient).

See the official GCP docs "Workload Identity Federation with GitLab CI".

### Fallback: Service Account key (base64)

Store a JSON key as a masked variable `GCP_SA_KEY_BASE64`. The tool will decode it to a temp file for ADC if `GCP_SA_KEY_BASE64` is present.

The code also respects a normal `GOOGLE_APPLICATION_CREDENTIALS` file.

## Configuration (env vars / CLI)

| Variable                    | Description                                      | Default             |
|-----------------------------|--------------------------------------------------|---------------------|
| `GITLAB_TOKEN`              | Token with api access to post discussions        | (required for post) |
| `GITLAB_URL`                | GitLab instance                                  | https://gitlab.com  |
| `VERTEX_PROJECT`            | GCP project hosting Vertex AI                    | —                   |
| `VERTEX_LOCATION`           | e.g. us-central1, europe-west4                   | us-central1         |
| `MODEL_ID`                  | Gemini model on Vertex                           | gemini-2.5-flash    |
| `AI_CR_SYSTEM_PROMPT_PATH`  | Custom system prompt (overrides packaged one)    | —                   |

CLI flags (`--project-id`, `--mr-iid`, `--post`, `--json`, `--diff-file` etc.) take precedence.

## Development

```bash
uv venv .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q
ruff check .
```

## Building the image

```bash
docker build -t gitlab-ai-cr:local .
```

Push to your GitLab container registry (or GHCR, etc.) and reference it from consumer projects.

## Project layout (key files)

- `src/gitlab_ai_cr/` — the tool
  - `models.py` — Pydantic `CodeReview` / `Issue` (this is the JSON contract)
  - `gitlab_client.py` — discussion creation + marker-based tracking
  - `gemini_client.py` — Vertex structured call
  - `review_orchestrator.py` — the glue (fetch → prompt → LLM → apply)
  - `prompt_builder.py` — previous-thread context, diff truncation, etc.
- `prompts/review_system.txt` — the instructions given to Gemini (includes tracking rules)
- `Dockerfile`, `.gitlab-ci.yml` (example), `pyproject.toml`

## Limitations / notes

- Large MRs: diff is truncated; very large changes may lose context.
- The quality is only as good as the prompt + the model you choose + any project context you give it.
- This is an assistive tool — it does not block merges.
- Costs: one Gemini call per review (plus the cheap GitLab API calls).

## License

MIT (or your org's preference).
