# syntax=docker/dockerfile:1.7
# The Autessa guardrail service for LiteLLM, built from the pinned preview packages in deps/python/.
# Build context is the repository root (see docker-compose.yml).
FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PORT=8080

RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

COPY deps/python/ /deps/

# Private preview: the packages come from private GitHub repos, so pass a read token as a build
# secret (never a build arg). The token is used for this one step only and is not stored in the image.
RUN --mount=type=secret,id=github_token,required=false \
    if [ -s /run/secrets/github_token ]; then \
      export GIT_CONFIG_COUNT=1 \
             GIT_CONFIG_KEY_0="url.https://x-access-token:$(cat /run/secrets/github_token)@github.com/.insteadOf" \
             GIT_CONFIG_VALUE_0="https://github.com/"; \
    fi && \
    pip install -r /deps/autessa-litellm-guardrail.txt

RUN useradd --create-home --uid 10001 guardrail
USER guardrail
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2)"
CMD ["autessa-litellm-guardrail"]
