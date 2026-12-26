# The API image. Build context: the repository root (see compose.yaml).
FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.12-slim
# Same layout as the repository, so the default paths in app/config.py work.
WORKDIR /srv/backend
ENV PATH=/srv/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --no-create-home app
COPY --from=build /srv/backend/.venv .venv
COPY backend/ ./
COPY docs/ /srv/docs/
COPY training-plan.json meal-plan.json /srv/
USER app
EXPOSE 8000
# One process: the failed-login counter lives in its memory.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
