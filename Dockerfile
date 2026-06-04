# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# System deps (git for any future git ops, ca-certs)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Use uv for fast, reproducible installs (copy only what we need first for layer cache)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Copy project metadata first
COPY pyproject.toml ./
# Copy source (editable not ideal in final image, but we do a normal wheel install below)
COPY src ./src
COPY prompts ./prompts  # in case any top-level reference
COPY README.md ./

# Install the package + runtime deps only (no dev)
RUN uv pip install --system .

# Default entrypoint is the console script
ENTRYPOINT ["gitlab-ai-cr"]
CMD ["--help"]
