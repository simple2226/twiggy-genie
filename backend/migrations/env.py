"""Runs migrations with the same connection code as the application."""

import asyncio

from alembic import context
from sqlalchemy import Connection

from twiggy.core.database import create_engine
from twiggy.core.models import Base
from twiggy.core.settings import Settings


def database_url() -> str:
    # Tests pass their own database here, so they never use DATABASE_URL.
    test_url: str | None = context.config.attributes.get("database_url")
    return test_url or Settings().database_url  # pyright: ignore[reportCallIssue]


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run() -> None:
    engine = create_engine(database_url())
    async with engine.connect() as connection:
        await connection.run_sync(run_migrations)
        await connection.commit()
    await engine.dispose()


asyncio.run(run())
