# Plates and Barbells

A self-hosted app for logging gym workouts, planning progression, and keeping a weekly menu
with a shopping list.

- `backend/`: FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL (Python 3.12, managed with `uv`)
- `frontend/`: React + TypeScript + Vite PWA (from milestone 2)
- `training-plan.json`, `meal-plan.json`: the initial plans, imported on first start

> Status: milestone 1 of 7. Deployment, DNS and AI-client setup are documented in milestone 7.

## Local setup (backend)

You need PostgreSQL 16 and [uv](https://docs.astral.sh/uv/).

```sh
createdb plates
createdb plates_test               # used by the tests

cd backend
cp .env.example .env               # then set INITIAL_USERNAME and INITIAL_PASSWORD
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

On first start the API creates your user from `INITIAL_USERNAME` / `INITIAL_PASSWORD` and
imports `training-plan.json` and `meal-plan.json` through the normal import path. This happens
once; after that the plans are ordinary data you can edit, export and re-import.

Interactive API docs: <http://localhost:8000/docs>. Use **POST /auth/login**, copy the token,
then click **Authorize** and paste it.

To change the password later: `uv run python -m app.cli set-password <username>`.

## Checks

```sh
cd backend
uv run pytest                      # needs the plates_test database (or TEST_DATABASE_URL)
uv run ruff check . && uv run ruff format --check .
```

## Plan packages

Training plans and meal plans are exported and imported as JSON "plan packages".

| Endpoint | Purpose |
|---|---|
| `POST /packages/validate` | Step 1: check a package and preview what it would create or change |
| `POST /packages/import` | Step 2: apply it (validated again first) |
| `GET /programs/{id}/export`, `GET /meal-plans/{id}/export` | Export as a package |
| `GET /exports/history.csv` | Every logged set as CSV |
| `GET /schemas` | Links to the JSON Schemas (public, no login) |

Both endpoints accept `mode=update|copy` (what to do when the id already exists) and
`activate=true|false`. Version 1 packages are upgraded automatically; the current version is 2.
Importing never deletes logged sessions or sets, and never deletes exercises or recipes.
