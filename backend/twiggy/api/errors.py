"""Turns refusals and invalid bodies into the shared error shape."""

from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from twiggy.api.rate_limit import RateLimitExceeded
from twiggy.contracts.cart import Diet
from twiggy.contracts.errors import ErrorBody, invalid_input_from_validation
from twiggy.contracts.eval_token import MAXIMUM_ALLERGENS
from twiggy.core.refusals import Refusal
from twiggy.core.settings import CITY_POINTS

ALLOWED_BY_FIELD: dict[str, object] = {
    "diet": [diet.value for diet in Diet],
    "city": list(CITY_POINTS),
    "allergens": f"A list of up to {MAXIMUM_ALLERGENS} strings.",
    "budget": "A whole number of rupees, 1 or more, or null.",
}


def error_response(
    status_code: int, body: ErrorBody, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(body.model_dump(mode="json"), status_code=status_code, headers=headers)


async def _handle_invalid_body(_: Request, error: Exception) -> JSONResponse:
    errors = cast(RequestValidationError, error).errors()
    # FastAPI puts "body" in front of every field name.
    without_prefix = [item | {"loc": item["loc"][1:]} for item in errors]
    return error_response(422, invalid_input_from_validation(without_prefix, ALLOWED_BY_FIELD))


async def _handle_refusal(_: Request, error: Exception) -> JSONResponse:
    return error_response(422, cast(Refusal, error).body)


async def _handle_rate_limit(_: Request, error: Exception) -> JSONResponse:
    exceeded = cast(RateLimitExceeded, error)
    return error_response(429, exceeded.body, {"Retry-After": str(exceeded.retry_after_seconds)})


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _handle_invalid_body)
    app.add_exception_handler(Refusal, _handle_refusal)
    app.add_exception_handler(RateLimitExceeded, _handle_rate_limit)
