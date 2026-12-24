"""The MCP endpoint. Tools validate, call the core and return its result."""

from typing import Final

from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from pydantic import AnyHttpUrl
from starlette.applications import Starlette

from twiggy.contracts.cart import Cart
from twiggy.core import carts
from twiggy.core.database import SessionFactory
from twiggy.core.settings import Settings
from twiggy.mcp.auth import DatabaseTokenVerifier, current_user_id
from twiggy.mcp.results import TwiggyMCPServer, strict_tool

MCP_PATH: Final = "/mcp"
LOCAL_HOSTS: Final = ("localhost", "127.0.0.1")

VIEW_CART_DESCRIPTION: Final = (
    "Show the user's current cart: dishes, quantities, total in rupees, ETA, limits in force "
    "and warnings. An empty cart is a normal result."
)


def build_mcp_server(session_factory: SessionFactory, settings: Settings) -> TwiggyMCPServer:
    async def view_cart() -> Cart:
        async with session_factory() as session:
            return await carts.view_cart(session, current_user_id())

    issuer = f"https://{next(iter(settings.public_hosts), 'localhost')}"
    return TwiggyMCPServer(
        "twiggy",
        title="Twiggy",
        version="0.1.0",
        tools=[
            strict_tool(
                view_cart,
                title="View the cart",
                description=VIEW_CART_DESCRIPTION,
                annotations=ToolAnnotations(
                    read_only_hint=True,
                    destructive_hint=False,
                    idempotent_hint=True,
                    open_world_hint=False,
                ),
            )
        ],
        token_verifier=DatabaseTokenVerifier(session_factory),
        # Without a resource URL the SDK does not advertise OAuth, which we do not offer yet.
        auth=AuthSettings(issuer_url=AnyHttpUrl(issuer), resource_server_url=None),
        # Uvicorn configures logging.
        log_level=None,
        # A stateless server has no change notifications to send.
        subscriptions=False,
    )


def transport_security(settings: Settings) -> TransportSecuritySettings:
    """Accept our own hostnames and local development. A missing Origin is always accepted."""
    return TransportSecuritySettings(
        allowed_hosts=[*settings.public_hosts, *(f"{host}:*" for host in LOCAL_HOSTS)],
        allowed_origins=[
            *(f"https://{host}" for host in settings.public_hosts),
            *(f"http://{host}:*" for host in LOCAL_HOSTS),
        ],
    )


def build_mcp_app(server: TwiggyMCPServer, settings: Settings) -> Starlette:
    return server.streamable_http_app(
        streamable_http_path=MCP_PATH,
        stateless_http=True,
        json_response=True,
        transport_security=transport_security(settings),
    )
