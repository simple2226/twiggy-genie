"""A real server on a free port, backed by a real Postgres database used only for tests."""

import asyncio
import os
import socket
import threading
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import asyncpg
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.core.database import create_engine, create_session_factory
from twiggy.core.settings import Settings
from twiggy.main import create_app

# DATABASE_URL is never read here, so the tests cannot reach the hosted database by accident.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://user:password@127.0.0.1:5432/twiggy_test"
)
BACKEND = Path(__file__).resolve().parents[1]
STARTUP_SECONDS = 15


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


async def create_database_if_missing() -> None:
    url = make_url(TEST_DATABASE_URL)
    connection = await asyncpg.connect(
        host=url.host, port=url.port, user=url.username, password=url.password, database="postgres"
    )
    try:
        exists = await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", url.database
        )
        if not exists:
            await connection.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    config = Config(BACKEND / "alembic.ini")
    config.attributes["database_url"] = TEST_DATABASE_URL
    return config


@pytest.fixture(scope="session")
def database_url(alembic_config: Config) -> str:
    asyncio.run(create_database_if_missing())
    command.upgrade(alembic_config, "head")
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def settings(database_url: str) -> Settings:
    return Settings(
        database_url=database_url,
        render_external_hostname="twiggy.example",
        allowed_hosts="food.example, api.food.example",
    )


@pytest.fixture(scope="session")
def server_url(settings: Settings) -> Iterator[str]:
    with socket.socket() as free_socket:
        free_socket.bind(("127.0.0.1", 0))
        port = free_socket.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(settings), port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + STARTUP_SECONDS
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline, "The test server did not start"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=STARTUP_SECONDS)


@pytest.fixture
async def session(database_url: str) -> AsyncIterator[AsyncSession]:
    engine = create_engine(database_url)
    async with create_session_factory(engine)() as open_session:
        yield open_session
    await engine.dispose()
