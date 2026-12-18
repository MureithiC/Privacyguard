# syntax=docker/dockerfile:1
# Single-container image for a low-cost public DEMO (e.g. Render free tier): the Next.js site and the FastAPI
# API run side by side; the site proxies /api to the API on 127.0.0.1. Tasks run inline (no Celery/Redis).
# Production should use the separate backend/frontend images (docs/10-hosting-and-deployment.md).
# Build from the repository root: docker build -f deploy/render/Dockerfile .

FROM node:22-slim AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1 BACKEND_URL=http://127.0.0.1:8000
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS py
WORKDIR /app
COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=py /install /usr/local
RUN useradd --system --uid 10001 --create-home pg
WORKDIR /app
COPY --chown=pg:pg backend/app ./app
COPY --chown=pg:pg backend/alembic ./alembic
COPY --chown=pg:pg backend/alembic.ini ./
COPY --from=web --chown=pg:pg /web/.next/standalone /web
COPY --from=web --chown=pg:pg /web/.next/static /web/.next/static
COPY --chown=pg:pg deploy/render/start.sh /start.sh
USER pg
EXPOSE 10000
CMD ["sh", "/start.sh"]
