FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.18 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Dependencies first, so that a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY twiggy ./twiggy
RUN uv sync --frozen --no-dev

RUN useradd --system --no-create-home twiggy
USER twiggy

# Migrations run before the server starts, so a failed migration never receives traffic.
# The platform's proxy is the only way in, so its forwarded headers are trusted.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory twiggy.main:create_app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
