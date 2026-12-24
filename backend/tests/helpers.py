"""Small clients shared by the tests."""

import json
import uuid
from typing import Any

import httpx2
from mcp import Client
from mcp.client.client import ConnectMode
from mcp.client.oauth import BearerAuth
from mcp_types import CallToolResult, TextContent

EXAMPLE_PROFILE: dict[str, Any] = {
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Pune",
    "budget": 500,
}


def request_eval_token(
    server_url: str, profile: object, client_ip: str | None = None
) -> httpx2.Response:
    # A fresh address per call keeps unrelated tests out of each other's rate limit.
    headers = {"CF-Connecting-IP": client_ip or str(uuid.uuid4())}
    return httpx2.post(f"{server_url}/api/eval/token", json=profile, headers=headers)


def create_token(server_url: str, **changes: Any) -> str:
    response = request_eval_token(server_url, EXAMPLE_PROFILE | changes)
    assert response.status_code == 200, response.text
    return response.json()["token"]


def connect(server_url: str, token: str, mode: ConnectMode = "auto") -> Client:
    return Client(f"{server_url}/mcp", mode=mode, auth=BearerAuth(token))


async def view_cart(server_url: str, token: str, mode: ConnectMode = "auto") -> dict[str, Any]:
    async with connect(server_url, token, mode) as client:
        result = await client.call_tool("view_cart", {})
    assert not result.is_error, result.content
    assert result.structured_content is not None
    return result.structured_content


def text_as_json(result: CallToolResult) -> dict[str, Any]:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return json.loads(block.text)


def initialize_request(protocol_version: str = "2025-11-25") -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": protocol_version,
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }


def post_mcp(
    server_url: str, token: str | None, message: dict[str, Any], **headers: str
) -> httpx2.Response:
    all_headers = {"Accept": "application/json, text/event-stream"} | {
        name.replace("_", "-"): value for name, value in headers.items()
    }
    if token is not None:
        all_headers["Authorization"] = f"Bearer {token}"
    return httpx2.post(f"{server_url}/mcp", json=message, headers=all_headers)
