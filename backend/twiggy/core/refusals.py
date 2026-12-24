"""How the core says no. API and MCP handlers turn this into their own reply format."""

from twiggy.contracts.errors import ErrorBody


class Refusal(Exception):
    def __init__(self, body: ErrorBody) -> None:
        super().__init__(body.message)
        self.body = body
