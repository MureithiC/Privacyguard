# syntax=docker/dockerfile:1
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

FROM base AS build
COPY pyproject.toml ./
COPY app ./app
RUN pip install --prefix=/install .

FROM base AS runtime
RUN useradd --system --uid 10001 --home /app privacyguard
COPY --from=build /install /usr/local
COPY --chown=privacyguard:privacyguard app ./app
COPY --chown=privacyguard:privacyguard alembic ./alembic
COPY --chown=privacyguard:privacyguard alembic.ini ./
USER privacyguard
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz').status==200 else 1)"
# Same image runs the API, the Celery worker and Celery beat; the command picks the role.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
