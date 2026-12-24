"""Connects the MCP SDK's bearer-token check to our token table."""

import uuid

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier

from twiggy.core.accounts import verify_token
from twiggy.core.database import SessionFactory


class DatabaseTokenVerifier(TokenVerifier):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._session_factory = session_factory

    async def verify_token(self, token: str) -> AccessToken | None:
        async with self._session_factory() as session:
            verified = await verify_token(session, token)
        if verified is None:
            return None
        user_id = str(verified.user_id)
        return AccessToken(
            token=token,
            client_id=user_id,
            subject=user_id,
            scopes=[],
            expires_at=int(verified.expires_at.timestamp()),
        )


def current_user_id() -> uuid.UUID:
    """The user behind this request. This is the only place a tool may learn who is calling."""
    access_token = get_access_token()
    if access_token is None or access_token.subject is None:
        raise RuntimeError("A tool ran without a verified token")
    return uuid.UUID(access_token.subject)
