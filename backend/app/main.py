"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.routing import Route

from app.api import ai, auth, meals, packages, pains, plans, workouts
from app.auth.rate_limit import LoginLimiter
from app.bootstrap import run_first_start
from app.config import Settings, get_settings
from app.db import get_db, get_session_factory
from app.mcp_server import create_mcp
from app.services.common import ConflictError, NotFoundError


def _operation_id(route: APIRoute) -> str:
    """Readable operation ids give readable names in the generated TypeScript client."""
    return route.name


def create_app(settings: Settings | None = None, run_bootstrap: bool = True) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if run_bootstrap:
            with get_session_factory()() as db:
                run_first_start(db, settings)
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        title="Plates and Barbells API",
        version="0.1.0",
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
    )
    # Looked up on every call, so tests can hand the MCP tools their own database session.
    app.state.open_db = contextmanager(get_db)
    mcp, mcp_endpoint = create_mcp(settings, lambda: app.state.open_db())
    app.state.login_limiter = LoginLimiter(
        settings.login_max_failures, settings.login_window_seconds, settings.login_lockout_seconds
    )

    origins = list(settings.cors_origins)
    if settings.is_development:
        origins += ["http://localhost:5173", "http://127.0.0.1:5173"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,  # the token travels in the Authorization header, not a cookie
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["Content-Disposition", "Retry-After"],
        max_age=600,
    )

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(NotFoundError)
    def not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse({"detail": f"No such {exc.args[0]}."}, status_code=404)

    @app.exception_handler(ConflictError)
    def conflict(_: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    app.include_router(auth.router)
    app.include_router(packages.router)
    app.include_router(plans.router)
    app.include_router(workouts.router)
    app.include_router(pains.router)
    app.include_router(meals.router)
    app.include_router(ai.router)
    app.router.routes.append(Route("/mcp", endpoint=mcp_endpoint))
    return app


logging.basicConfig(level=logging.INFO)
app = create_app()
