"""Builds the one web application that serves the API and the MCP endpoint."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from twiggy.api.errors import install_error_handlers
from twiggy.api.eval_token import build_eval_token_router
from twiggy.api.health import build_health_router
from twiggy.core.database import create_engine, create_session_factory
from twiggy.core.settings import Settings
from twiggy.mcp.server import build_mcp_app, build_mcp_server


def create_app(settings: Settings | None = None) -> FastAPI:
    # The database URL comes from the environment, which the type checker cannot see.
    settings = settings or Settings()  # pyright: ignore[reportCallIssue]
    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    mcp_server = build_mcp_server(session_factory, settings)
    mcp_app = build_mcp_app(mcp_server, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        # FastAPI does not run a mounted app's own lifespan.
        async with mcp_server.session_manager.run():
            yield
        await engine.dispose()

    app = FastAPI(title="Twiggy", lifespan=lifespan)
    install_error_handlers(app)
    app.include_router(build_health_router(session_factory))
    app.include_router(build_eval_token_router(session_factory))
    # Last, because a mount at "/" catches everything. Mounting at "/mcp" would redirect clients.
    app.mount("/", mcp_app)
    return app
