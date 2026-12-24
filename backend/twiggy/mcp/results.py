"""Makes the SDK follow our contract: strict arguments and one error shape."""

import logging
import uuid
from collections.abc import Callable, Mapping
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.tools import Tool
from mcp_types import CallToolResult, InputRequiredResult, TextContent, ToolAnnotations
from pydantic import ValidationError, create_model

from twiggy.contracts.errors import ErrorBody, ErrorCode, invalid_input_from_validation
from twiggy.core.refusals import Refusal

logger = logging.getLogger(__name__)


def strict_tool(
    function: Callable[..., Any],
    *,
    title: str | None = None,
    description: str | None = None,
    annotations: ToolAnnotations | None = None,
) -> Tool:
    """A tool that refuses unknown arguments. The SDK would silently ignore them."""
    tool = Tool.from_function(
        function, title=title, description=description, annotations=annotations
    )
    tool.fn_metadata.arg_model = create_model(
        "StrictArguments",
        __base__=tool.fn_metadata.arg_model,
        __cls_kwargs__={"extra": "forbid"},
    )
    tool.parameters = {**tool.parameters, "additionalProperties": False}
    return tool


def _internal_error(tool_name: str, cause: BaseException) -> ErrorBody:
    request_id = str(uuid.uuid4())
    logger.error("Tool %s failed, request %s", tool_name, request_id, exc_info=cause)
    return ErrorBody(
        code=ErrorCode.INTERNAL_ERROR,
        message="Something went wrong on our side.",
        next_step="Retry once, then stop and tell the user.",
        details={"request_id": request_id},
    )


def _error_result(body: ErrorBody) -> CallToolResult:
    # Text only. TypeScript clients check structured content against the tool's output schema
    # even for errors, and would replace our message with a schema failure.
    return CallToolResult(
        content=[TextContent(type="text", text=body.model_dump_json())], is_error=True
    )


class TwiggyMCPServer(MCPServer[Any]):
    """An MCP server whose tool failures always carry a code, a message and a next step."""

    def __init__(self, name: str, *, tools: list[Tool], **options: Any) -> None:
        super().__init__(name, tools=tools, **options)
        self._properties_by_tool: dict[str, Mapping[str, object]] = {
            tool.name: tool.parameters.get("properties", {}) for tool in tools
        }

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context[Any, Any] | None = None
    ) -> CallToolResult | InputRequiredResult:
        try:
            return await super().call_tool(name, arguments, context)
        except ToolError as error:
            # An unknown tool has no cause. The SDK's own reply names it, so let that through.
            if error.__cause__ is None:
                raise
            return _error_result(self._describe(name, error.__cause__))

    def _describe(self, tool_name: str, cause: BaseException) -> ErrorBody:
        if isinstance(cause, Refusal):
            return cause.body
        if isinstance(cause, ValidationError) and cause.title == "StrictArguments":
            errors = cause.errors(include_input=False, include_url=False)
            return invalid_input_from_validation(errors, self._properties_by_tool[tool_name])
        return _internal_error(tool_name, cause)
