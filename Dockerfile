# Multi-stage secure rootless Dockerfile for End2EndAutomation Platform
FROM node:24-slim AS frontend
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim AS builder

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Build the pinned Pillow source with PNG, JPEG and font support.
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libjpeg-dev zlib1g-dev libfreetype6-dev && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
# Exclude notebook and development tools from the runtime.
RUN grep -Ev '^(notebook|nbconvert|ruff)==' requirements.txt > runtime.txt && \
    pip install --no-cache-dir --user -r runtime.txt

# Final production stage
FROM python:3.12-slim AS runner
RUN apt-get update && apt-get install -y --no-install-recommends git libjpeg62-turbo libfreetype6 zlib1g && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000

# Create non-root user for security compliance
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/bash -m appuser

# Isolated parser processes ignore user site-packages. Keep dependencies root-owned.
COPY --from=builder /root/.local/ /usr/local/

# Copy application source code
COPY --chown=appuser:appgroup app.py gunicorn.conf.py ./
COPY --from=frontend /web/dist/ ./web/dist/
COPY --chown=appuser:appgroup services/ ./services/
COPY --chown=appuser:appgroup observability/ ./observability/

COPY --chown=appuser:appgroup README.md CHECKLIST.md ./
COPY --chown=appuser:appgroup bmf-ai-agents/docs/API_DESIGN.md ./bmf-ai-agents/docs/
COPY --chown=appuser:appgroup bmf-ai-agents/mcp_demo/server.py ./bmf-ai-agents/mcp_demo/
RUN install -d -o appuser -g appgroup -m 0700 /app/.ai-originals /home/appuser/.cache/chroma

USER appuser
RUN python -I -c "import defusedxml.ElementTree, pypdf.errors"

EXPOSE 5000

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/healthz', timeout=3)" || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--threads", "2", "app:app"]
