FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN groupadd --system --gid 10001 glassi \
    && useradd --system --uid 10001 --gid glassi --home-dir /nonexistent --shell /usr/sbin/nologin glassi

COPY pyproject.toml README.md ./
COPY app ./app
COPY scripts ./scripts
COPY alembic.ini ./
COPY alembic ./alembic

RUN python -m pip install --no-cache-dir '.[web]' \
    && mkdir -p /var/lib/glassi \
    && chown -R glassi:glassi /var/lib/glassi

ENV DATABASE_URL=sqlite+aiosqlite:////var/lib/glassi/glassi.db

USER 10001:10001

CMD ["python", "-m", "app"]
