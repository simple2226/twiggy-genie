"""Users, profiles and bearer tokens."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Final, NamedTuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.contracts.cart import Diet
from twiggy.contracts.errors import invalid_input
from twiggy.core.models import ApiToken, Cart, Profile, User
from twiggy.core.refusals import Refusal
from twiggy.core.settings import CITY_POINTS
from twiggy.core.vocabulary import normalise_allergens, normalise_city, normalise_diet

TOKEN_PREFIX: Final = "twg_"  # noqa: S105 - a public prefix, not a secret
TOKEN_LIFETIME: Final = timedelta(days=30)
# The largest value the column holds. No order can reach it, so a higher budget means the same.
LARGEST_BUDGET: Final = 2_147_483_647


class VerifiedToken(NamedTuple):
    user_id: uuid.UUID
    expires_at: datetime


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _build_profile(
    user_id: uuid.UUID, diet: str, allergens: list[str], city: str, budget: int | None
) -> Profile:
    known_diet = normalise_diet(diet)
    if known_diet is None:
        allowed_diets = [option.value for option in Diet]
        raise Refusal(invalid_input("diet", "diet is not one we know.", allowed_diets))
    known_city = normalise_city(city)
    if known_city is None:
        raise Refusal(invalid_input("city", "Twiggy does not serve this city.", list(CITY_POINTS)))
    normalised = normalise_allergens(allergens)
    point = CITY_POINTS[known_city]
    return Profile(
        user_id=user_id,
        diet=known_diet.value,
        excluded_allergens=[tag.value for tag in normalised.known],
        unverified_allergens=normalised.unverified,
        city=known_city,
        address=f"Default delivery point, {known_city}",
        latitude=point.latitude,
        longitude=point.longitude,
        budget=None if budget is None else min(budget, LARGEST_BUDGET),
    )


async def create_eval_user(
    session: AsyncSession, *, diet: str, allergens: list[str], city: str, budget: int | None
) -> str:
    """Create a user, profile and open cart, and return the token. Only its hash is stored."""
    user = User(id=uuid.uuid4())
    profile = _build_profile(user.id, diet, allergens, city, budget)
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    session.add(user)
    # The other rows refer to the user, so it has to exist first.
    await session.flush()
    session.add_all(
        [
            profile,
            Cart(user_id=user.id),
            ApiToken(
                user_id=user.id,
                token_hash=_hash_token(token),
                label="eval",
                expires_at=datetime.now(UTC) + TOKEN_LIFETIME,
            ),
        ]
    )
    await session.commit()
    return token


async def verify_token(session: AsyncSession, token: str) -> VerifiedToken | None:
    if not token.startswith(TOKEN_PREFIX):
        return None
    query = select(ApiToken.user_id, ApiToken.expires_at).where(
        ApiToken.token_hash == _hash_token(token), ApiToken.expires_at > datetime.now(UTC)
    )
    row = (await session.execute(query)).one_or_none()
    return None if row is None else VerifiedToken(row.user_id, row.expires_at)
