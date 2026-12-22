# One file, two outputs, like frontend/Dockerfile: the `dev` stage that
# docker-compose.yml runs, and the default `runtime` stage a release publishes
# as ghcr.io/django-crm/bottlecrm-backend.
FROM python:3.12-slim-bookworm AS base

# Prevent Python from buffering stdout/stderr (useful for Docker logs)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install system dependencies for WeasyPrint (cairo, pango) and PostgreSQL
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    libcairo2 \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install uv (fast Python package manager).
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv

# Outside /app, so neither the source copy nor the dev bind mount hides it.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
# Put the venv's binaries on PATH so `python`, `gunicorn`, `celery` etc. resolve.
ENV PATH="/opt/venv/bin:$PATH"

COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./

EXPOSE 8000


FROM base AS dev
RUN uv sync --frozen --no-install-project
COPY backend/ .


FROM base AS runtime
RUN uv sync --frozen --no-install-project --no-dev --no-cache
COPY backend/ .
COPY docker/backend/start.sh /usr/local/bin/start-api

# The settings module logs to two files in the working directory. Pointing them
# at stdout puts them in `docker logs` instead of a file nobody rotates.
RUN useradd --system --uid 10001 --home-dir /app app \
    && SECRET_KEY=build-only DEBUG=True python manage.py collectstatic --noinput \
    && mkdir -p media && chown app media \
    && ln -sf /dev/stdout server.log \
    && ln -sf /dev/stdout security_audit.log

USER app
CMD ["start-api"]
