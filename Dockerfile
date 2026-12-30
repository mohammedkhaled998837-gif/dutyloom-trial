# A locked, non-root runtime for the CLI. Build from the committed lockfile.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src

RUN pip install --no-cache-dir uv \
    && uv sync --locked --no-dev --no-install-project \
    && uv pip install --system --no-cache-dir --no-deps .

RUN useradd --create-home --uid 10001 dutyloom \
    && mkdir -p /data \
    && chown -R dutyloom:dutyloom /data /app
USER dutyloom

# The image is one identity: every write made inside the container is attributed to
# it, and the health check below is a command like any other - without an actor it
# exits 2, which would make a healthy container look unhealthy for ever.
ENV DUTYLOOM_DB_PATH=/data/dutyloom.db \
    DUTYLOOM_ACTOR=container

# The health check asks the database, not the binary: a container whose volume is
# full or whose schema is behind is unhealthy even though `--help` still prints.
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD dutyloom data health > /dev/null || exit 1

ENTRYPOINT ["dutyloom"]
CMD ["--help"]
