"""Two health checks: one for the hosting platform, one for people and tests."""

import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from twiggy.core.database import RETRYABLE_ERRORS, SessionFactory

logger = logging.getLogger(__name__)


def build_health_router(session_factory: SessionFactory) -> APIRouter:
    router = APIRouter(prefix="/api/health", tags=["health"])

    @router.get("/live")
    async def live() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        """Never touches the database: Render calls this every few seconds."""
        return {"status": "ok"}

    @router.get("")
    async def health() -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        try:
            async with session_factory() as session:
                await session.execute(text("SELECT 1"))
        except (SQLAlchemyError, *RETRYABLE_ERRORS) as error:
            logger.warning("Health check cannot reach the database: %s", type(error).__name__)
            body = {"status": "unavailable", "database": "unavailable"}
            return JSONResponse(body, status_code=503)
        return JSONResponse({"status": "ok", "database": "ok"})

    return router
