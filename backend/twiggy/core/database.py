"""Connections to Postgres, written to survive Neon putting the database to sleep."""

import asyncio
import logging
import ssl
from typing import Any, Final

import asyncpg
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

logger = logging.getLogger(__name__)

SessionFactory = async_sessionmaker[AsyncSession]

# Waking normally takes under a second; this leaves room for a slow day.
CONNECT_TIMEOUT_SECONDS: Final = 10
RETRY_PAUSE_SECONDS: Final = 0.5
TLS_MODES: Final = frozenset({"require", "verify-ca", "verify-full"})
# OSError covers timeouts, refused connections and resets. A wrong password is not listed.
RETRYABLE_ERRORS: Final = (
    OSError,
    asyncpg.CannotConnectNowError,
    asyncpg.PostgresConnectionError,
)


def connection_options(database_url: str) -> dict[str, Any]:
    """Options for asyncpg, which rejects the sslmode and channel_binding in Neon's URLs."""
    url = make_url(database_url)
    needs_tls = url.query.get("sslmode") in TLS_MODES
    return {
        "host": url.host,
        "port": url.port or 5432,
        "user": url.username,
        "password": url.password,
        "database": url.database,
        "timeout": CONNECT_TIMEOUT_SECONDS,
        # The default context checks the certificate and the hostname.
        "ssl": ssl.create_default_context() if needs_tls else None,
    }


async def _connect_with_one_retry(options: dict[str, Any]) -> Any:
    """Retries connecting only. A query is never repeated, so nothing can run twice."""
    try:
        return await asyncpg.connect(**options)
    except RETRYABLE_ERRORS as error:
        logger.warning("Database connection failed (%s); retrying once", type(error).__name__)
        await asyncio.sleep(RETRY_PAUSE_SECONDS)
        return await asyncpg.connect(**options)


def create_engine(database_url: str) -> AsyncEngine:
    options = connection_options(database_url)

    async def connect() -> Any:
        return await _connect_with_one_retry(options)

    return create_async_engine(
        "postgresql+asyncpg://",
        async_creator=connect,
        # Replaces pooled connections that Neon closed when it went to sleep.
        pool_pre_ping=True,
        # Values such as token hashes stay out of error messages.
        hide_parameters=True,
    )


def create_session_factory(engine: AsyncEngine) -> SessionFactory:
    return async_sessionmaker(engine, expire_on_commit=False)
