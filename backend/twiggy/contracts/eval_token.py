"""Request and response of POST /api/eval/token (specs/00-contract.md, section 6)."""

from typing import Annotated, Final

from pydantic import BaseModel, Field

MAXIMUM_ALLERGENS: Final = 50


class EvalTokenRequest(BaseModel):
    """Unknown fields are ignored, so an extra one cannot break the organisers' tests."""

    diet: str
    allergens: list[str] = Field(default_factory=list[str], max_length=MAXIMUM_ALLERGENS)
    city: str
    # Strict, so that "500" and true are refused as the wrong type.
    budget: Annotated[int, Field(strict=True, ge=1)] | None = None


class EvalTokenResponse(BaseModel):
    token: str = Field(pattern="^twg_")
