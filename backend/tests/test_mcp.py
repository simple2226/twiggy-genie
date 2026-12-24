"""Acceptance tests A1, A2 and A7, both protocol eras, hostnames and error shape."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
from mcp import Client
from mcp.client.client import ConnectMode
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from tests.helpers import (
    connect,
    create_token,
    initialize_request,
    post_mcp,
    text_as_json,
    view_cart,
)
from tests.test_eval_token import hash_of
from twiggy.core.models import ApiToken, Cart
from twiggy.mcp.results import TwiggyMCPServer, strict_tool

EMPTY_CART: dict[str, Any] = {
    "restaurant": None,
    "items": [],
    "total": 0,
    "prep_minutes": None,
    "travel_minutes": None,
    "eta_minutes": None,
    "limits": {"diet": "veg", "excluded_allergens": ["peanut"], "unverified_allergens": []},
    "warnings": [],
}


# Access


@pytest.mark.parametrize("token", [None, "wrong", "twg_wrong"])
def test_missing_or_wrong_token(server_url: str, token: str | None) -> None:
    response = post_mcp(server_url, token, initialize_request())
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


@pytest.mark.parametrize("header", [b"Bearer", b"Basic dHdnXw==", b"Bearer twg_\xc3\xa9"])
def test_malformed_authorization_header(server_url: str, header: bytes) -> None:
    # Bytes, because the client refuses to encode some of these itself.
    headers = [(b"Authorization", header), (b"Accept", b"application/json")]
    response = httpx2.post(f"{server_url}/mcp", json=initialize_request(), headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


async def test_expired_token(server_url: str, session: AsyncSession) -> None:
    token = create_token(server_url)
    assert post_mcp(server_url, token, initialize_request()).status_code == 200
    await session.execute(
        update(ApiToken)
        .where(ApiToken.token_hash == hash_of(token))
        .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await session.commit()
    response = post_mcp(server_url, token, initialize_request())
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Bearer")


async def test_two_tokens_are_two_users(server_url: str, session: AsyncSession) -> None:
    first = create_token(server_url, diet="jain", allergens=["egg"])
    second = create_token(server_url, diet="nonveg", allergens=[])
    first_cart, second_cart = (
        await view_cart(server_url, first),
        await view_cart(server_url, second),
    )
    assert (first_cart["limits"]["diet"], first_cart["limits"]["excluded_allergens"]) == (
        "jain",
        ["egg"],
    )
    assert (second_cart["limits"]["diet"], second_cart["limits"]["excluded_allergens"]) == (
        "nonveg",
        [],
    )

    query = (
        select(Cart.id, Cart.user_id)
        .join(ApiToken, ApiToken.user_id == Cart.user_id)
        .where(ApiToken.token_hash.in_([hash_of(first), hash_of(second)]))
    )
    carts = (await session.execute(query)).all()
    assert len({cart.id for cart in carts}) == len({cart.user_id for cart in carts}) == 2


# Protocol versions


@pytest.mark.parametrize(
    ("mode", "expected_version"),
    [("legacy", "2025-11-25"), ("2026-07-28", "2026-07-28"), ("auto", "2026-07-28")],
)
async def test_sdk_clients(server_url: str, mode: ConnectMode, expected_version: str) -> None:
    token = create_token(server_url)
    async with connect(server_url, token, mode) as client:
        assert client.protocol_version == expected_version
        result = await client.call_tool("view_cart", {})
    assert result.structured_content == EMPTY_CART
    assert text_as_json(result) == EMPTY_CART


@pytest.mark.parametrize("version", ["2025-03-26", "2025-06-18", "2025-11-25"])
def test_raw_2025_handshake(server_url: str, version: str) -> None:
    token = create_token(server_url)
    started = post_mcp(server_url, token, initialize_request(version))
    assert started.json()["result"]["protocolVersion"] == version
    assert "mcp-session-id" not in started.headers

    ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    assert post_mcp(server_url, token, ready, MCP_Protocol_Version=version).status_code == 202

    call: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "view_cart", "arguments": {}},
    }
    called = post_mcp(server_url, token, call, MCP_Protocol_Version=version)
    assert called.json()["result"]["structuredContent"] == EMPTY_CART


# Hostnames and origins. None of the requests above send an Origin header.


@pytest.mark.parametrize(
    ("host", "status"),
    [
        ("twiggy.example", 200),
        ("food.example", 200),
        ("api.food.example", 200),
        ("evil.example", 421),
    ],
)
def test_allowed_hosts(server_url: str, host: str, status: int) -> None:
    token = create_token(server_url)
    response = post_mcp(server_url, token, initialize_request(), Host=host)
    assert "origin" not in response.request.headers
    assert response.status_code == status


@pytest.mark.parametrize(
    ("origin", "status"),
    [
        ("https://twiggy.example", 200),
        ("https://food.example", 200),
        ("http://localhost:6274", 200),
        ("https://evil.example", 403),
    ],
)
def test_allowed_origins(server_url: str, origin: str, status: int) -> None:
    token = create_token(server_url)
    response = post_mcp(server_url, token, initialize_request(), Origin=origin)
    assert response.status_code == status


# Tool definition and errors


async def test_tool_list(server_url: str) -> None:
    async with connect(server_url, create_token(server_url)) as client:
        tools = (await client.list_tools()).tools
    assert [tool.name for tool in tools] == ["view_cart"]
    tool = tools[0]
    assert tool.title == "View the cart"
    assert tool.description == (
        "Show the user's current cart: dishes, quantities, total in rupees, ETA, limits in force "
        "and warnings. An empty cart is a normal result."
    )
    assert tool.input_schema == {"type": "object", "properties": {}, "additionalProperties": False}
    assert tool.annotations is not None
    assert tool.annotations.model_dump(exclude_none=True) == {
        "read_only_hint": True,
        "destructive_hint": False,
        "idempotent_hint": True,
        "open_world_hint": False,
    }
    assert tool.output_schema is not None
    assert set(tool.output_schema["required"]) == set(EMPTY_CART)


@pytest.mark.parametrize("argument", ["user_id", "delivery_address"])
async def test_unknown_argument_is_refused(server_url: str, argument: str) -> None:
    async with connect(server_url, create_token(server_url)) as client:
        result = await client.call_tool("view_cart", {argument: "someone-else"})
    assert result.is_error
    # TypeScript clients reject structured content on errors, so it must stay absent.
    assert result.structured_content is None
    error = text_as_json(result)
    assert (error["code"], error["details"]["field"]) == ("INVALID_INPUT", argument)
    assert argument in error["message"]
    assert "someone-else" not in str(error)
    assert error["next_step"]


async def test_a_crash_reveals_nothing() -> None:
    class Nothing(BaseModel):
        pass

    async def crash() -> Nothing:
        raise RuntimeError("postgresql://secret")

    server = TwiggyMCPServer("test", tools=[strict_tool(crash)], log_level=None)
    async with Client(server) as client:
        result = await client.call_tool("crash", {})
    error = text_as_json(result)
    assert result.is_error
    assert error["code"] == "INTERNAL_ERROR"
    assert error["details"]["request_id"]
    assert "secret" not in str(error)
