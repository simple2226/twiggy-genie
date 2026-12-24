"""Health checks, Neon connection strings, reconnecting after a sleep, and the migration."""

import ssl
from typing import Any

import asyncpg
import httpx2
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from twiggy.core import database
from twiggy.core.database import connection_options, create_engine
from twiggy.core.settings import Settings
from twiggy.main import create_app

NEON_URL = "postgresql://owner:p%40ss@ep-x.ap-southeast-1.aws.neon.tech/neondb"


def test_health_with_a_working_database(server_url: str) -> None:
    response = httpx2.get(f"{server_url}/api/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok", "database": "ok"})
    assert httpx2.get(f"{server_url}/api/health/live").status_code == 200


async def test_health_without_a_database() -> None:
    # Port 1 refuses connections, so any database use would fail.
    app = create_app(Settings(database_url="postgresql://user:password@127.0.0.1:1/none"))
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
        live = await client.get("/api/health/live")
        full = await client.get("/api/health")
    assert (live.status_code, live.json()) == (200, {"status": "ok"})
    assert (full.status_code, full.json()["database"]) == (503, "unavailable")


def test_neon_connection_string() -> None:
    options = connection_options(f"{NEON_URL}?sslmode=require&channel_binding=require")
    assert options["host"] == "ep-x.ap-southeast-1.aws.neon.tech"
    assert (options["user"], options["password"], options["database"]) == (
        "owner",
        "p@ss",
        "neondb",
    )
    assert isinstance(options["ssl"], ssl.SSLContext)
    assert options["ssl"].verify_mode == ssl.CERT_REQUIRED
    assert options["ssl"].check_hostname
    assert not {"sslmode", "channel_binding"} & options.keys()


def test_local_connection_string_has_no_tls() -> None:
    options = connection_options("postgresql+asyncpg://user:password@localhost:5432/twiggy")
    assert (options["port"], options["ssl"]) == (5432, None)


class FlakyConnect:
    """Fails a set number of times, then connects for real."""

    def __init__(self, failures: list[Exception]) -> None:
        self.failures = failures
        self.calls = 0
        self.real_connect: Any = asyncpg.connect

    async def __call__(self, **options: Any) -> Any:
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return await self.real_connect(**options)


@pytest.mark.parametrize(
    "failure", [TimeoutError(), ConnectionResetError(), asyncpg.CannotConnectNowError("waking")]
)
async def test_first_connection_is_retried_once(
    database_url: str, monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    flaky = FlakyConnect([failure])
    monkeypatch.setattr(database.asyncpg, "connect", flaky)
    engine = create_engine(database_url)
    async with engine.connect() as connection:
        assert (await connection.execute(text("SELECT 1"))).scalar_one() == 1
    await engine.dispose()
    assert flaky.calls == 2


@pytest.mark.parametrize(
    ("failures", "expected_error", "expected_calls"),
    [
        ([TimeoutError(), TimeoutError(), TimeoutError()], TimeoutError, 2),
        ([asyncpg.InvalidPasswordError("no")], OperationalError, 1),
    ],
    ids=["gives up after one retry", "never retries a wrong password"],
)
async def test_retry_limits(
    database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    failures: list[Exception],
    expected_error: type[Exception],
    expected_calls: int,
) -> None:
    flaky = FlakyConnect(failures)
    monkeypatch.setattr(database.asyncpg, "connect", flaky)
    engine = create_engine(database_url)
    with pytest.raises(expected_error):
        async with engine.connect():
            pass
    await engine.dispose()
    assert flaky.calls == expected_calls


async def test_query_after_the_server_closed_idle_connections(database_url: str) -> None:
    """Neon closes every connection when it goes to sleep."""
    sleeper, other = create_engine(database_url), create_engine(database_url)
    async with sleeper.connect() as connection:
        process_id = (await connection.execute(text("SELECT pg_backend_pid()"))).scalar_one()
    async with other.connect() as connection:
        await connection.execute(text("SELECT pg_terminate_backend(:id)"), {"id": process_id})
    async with sleeper.connect() as connection:
        new_id = (await connection.execute(text("SELECT pg_backend_pid()"))).scalar_one()
    await sleeper.dispose()
    await other.dispose()
    assert new_id != process_id


def test_migration_matches_the_models(database_url: str, alembic_config: Config) -> None:
    command.check(alembic_config)
