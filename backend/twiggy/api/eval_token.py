"""POST /api/eval/token: a public endpoint that gives the organisers' tests a fresh user."""

from typing import Final

from fastapi import APIRouter, Depends

from twiggy.api.rate_limit import RateLimiter
from twiggy.contracts.eval_token import EvalTokenRequest, EvalTokenResponse
from twiggy.core.accounts import create_eval_user
from twiggy.core.database import SessionFactory

REQUESTS_PER_MINUTE: Final = 60


def build_eval_token_router(session_factory: SessionFactory) -> APIRouter:
    router = APIRouter(prefix="/api/eval", tags=["eval"])
    limiter = RateLimiter(REQUESTS_PER_MINUTE)

    @router.post("/token", dependencies=[Depends(limiter.check)])
    async def create_eval_token(  # pyright: ignore[reportUnusedFunction]
        profile: EvalTokenRequest,
    ) -> EvalTokenResponse:
        async with session_factory() as session:
            token = await create_eval_user(
                session,
                diet=profile.diet,
                allergens=profile.allergens,
                city=profile.city,
                budget=profile.budget,
            )
        return EvalTokenResponse(token=token)

    return router
