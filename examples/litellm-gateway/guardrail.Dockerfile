# syntax=docker/dockerfile:1.7
# The Autessa guardrail service for LiteLLM, installed from PyPI with the versions pinned in deps/python/.
# Build context is the repository root (see docker-compose.yml).
FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PORT=8080

COPY deps/python/ /deps/

RUN pip install -r /deps/autessa-litellm-guardrail.txt

RUN useradd --create-home --uid 10001 guardrail
USER guardrail
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2)"
CMD ["autessa-litellm-guardrail"]
