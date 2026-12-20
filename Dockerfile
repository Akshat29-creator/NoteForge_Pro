# ==============================================================================
# NoteForge Pro — Multi-stage Production Dockerfile
# Stage 1: Build React app (dist/), Admin Console (dist-admin/), Landing (dist-landing/)
# Stage 2: Python 3.12 slim runtime + tini + Playwright Chromium (--disable-gpu)
# ==============================================================================

FROM node:25-alpine@sha256:bdf2cca6fe3dabd014ea60163eca3f0f7015fbd5c7ee1b0e9ccb4ced6eb02ef4 AS frontend-build

WORKDIR /build/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
# Landing Vite config expects sibling config/content assets if imported; keep root minimal
COPY config/ /build/config/
COPY content/ /build/content/

# Build all three bundles cleanly inside Docker (including regenerating dist-landing/)
RUN npm run build \
    && npx vite build --config vite.admin.config.ts \
    && npx vite build --config vite.landing.config.ts

# Stage offline vendor assets required by backend/main.py (zero CDNs!)
RUN mkdir -p /build/vendor/katex /build/vendor/mermaid /build/vendor/chartjs /build/vendor/@fontsource \
    && cp -r node_modules/katex/dist /build/vendor/katex/dist \
    && cp -r node_modules/mermaid/dist /build/vendor/mermaid/dist \
    && cp -r node_modules/chart.js/dist /build/vendor/chartjs/dist \
    && cp -r node_modules/@fontsource/* /build/vendor/@fontsource/


FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HOME=/home/noteforge

RUN apt-get update && apt-get install -y --no-install-recommends \
        tini \
        curl \
        ca-certificates \
        libpq5 \
        libatomic1 \
        fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged runtime user (UID/GID 10001)
RUN groupadd -g 10001 noteforge \
    && useradd -u 10001 -g 10001 -m -d /home/noteforge -s /usr/sbin/nologin noteforge

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /ms-playwright \
    && playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright \
    && rm -rf /var/lib/apt/lists/* /root/.cache

# Copy built frontends and offline vendor assets (zero CDNs)
COPY --from=frontend-build --chown=10001:10001 /build/frontend/dist /app/frontend/dist
COPY --from=frontend-build --chown=10001:10001 /build/frontend/dist-admin /app/frontend/dist-admin
COPY --from=frontend-build --chown=10001:10001 /build/dist-landing /app/dist-landing
COPY --from=frontend-build --chown=10001:10001 /build/vendor/katex/dist /app/frontend/node_modules/katex/dist
COPY --from=frontend-build --chown=10001:10001 /build/vendor/mermaid/dist /app/frontend/node_modules/mermaid/dist
COPY --from=frontend-build --chown=10001:10001 /build/vendor/chartjs/dist /app/frontend/node_modules/chart.js/dist
COPY --from=frontend-build --chown=10001:10001 /build/vendor/@fontsource /app/frontend/node_modules/@fontsource

# Copy application source & static resources (never data/, .env, backups/, samples/)
COPY --chown=10001:10001 backend /app/backend
COPY --chown=10001:10001 worker /app/worker
COPY --chown=10001:10001 noteforge /app/noteforge
COPY --chown=10001:10001 migrations /app/migrations
COPY --chown=10001:10001 alembic.ini /app/alembic.ini
COPY --chown=10001:10001 docker/migrate /app/docker/migrate
COPY --chown=10001:10001 config /app/config
COPY --chown=10001:10001 prompts /app/prompts
COPY --chown=10001:10001 themes /app/themes
COPY --chown=10001:10001 kb /app/kb
COPY --chown=10001:10001 content /app/content
COPY --chown=10001:10001 evals /app/evals
COPY --chown=10001:10001 scripts /app/scripts

# Mount point for ephemeral tmpfs when running read_only: true
RUN mkdir -p /app/data/uploads /app/data/exports && chown -R 10001:10001 /app/data

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/healthz >/dev/null || exit 1

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
