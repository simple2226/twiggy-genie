"""The one refusal shape shared by the API and the MCP tools (specs/00-contract.md, section 1)."""

from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ErrorCode(StrEnum):
    INVALID_INPUT = "INVALID_INPUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    # API only: tools have no rate limit.
    RATE_LIMITED = "RATE_LIMITED"


class ErrorBody(BaseModel):
    code: ErrorCode
    message: str = Field(description="One plain sentence saying what was refused and why.")
    next_step: str = Field(description="What the caller should do now.")
    details: dict[str, Any] = Field(default_factory=dict[str, Any])


def invalid_input(field: str, message: str, allowed: object) -> ErrorBody:
    return ErrorBody(
        code=ErrorCode.INVALID_INPUT,
        message=message,
        next_step=f"Correct {field} and try again.",
        details={"field": field, "allowed": allowed},
    )


def invalid_input_from_validation(
    errors: Sequence[Any], allowed_by_field: Mapping[str, object]
) -> ErrorBody:
    """Describe the first pydantic error without repeating the rejected value."""
    error: Mapping[str, Any] = errors[0]
    path = [str(part) for part in error["loc"]]
    field = ".".join(path) or "body"
    if error["type"] == "extra_forbidden":
        known = list(allowed_by_field)
        return invalid_input(field, f"{field} is not an argument of this tool.", known)
    allowed = allowed_by_field.get(path[0]) if path else None
    if error["type"] == "missing":
        return invalid_input(field, f"{field} is required.", allowed)
    return invalid_input(field, f"{field} is not valid: {error['msg']}.", allowed)
