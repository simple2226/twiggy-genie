"""Reading carts. Dishes and cart limits arrive in later sessions."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from twiggy.contracts.cart import Allergen, Cart, CartWarning, Diet, Limits, WarningCode
from twiggy.core import models


def _unverified_allergen_warnings(unverified_allergens: list[str]) -> list[CartWarning]:
    if not unverified_allergens:
        return []
    names = ", ".join(unverified_allergens)
    return [
        CartWarning(
            code=WarningCode.UNVERIFIED_ALLERGEN,
            message=f"We have no allergen tag for {names}, so we can only check dish names.",
        ),
        CartWarning(
            code=WarningCode.SECOND_CONFIRMATION,
            message=f"Ordering will need a second confirmation because we cannot verify {names}.",
        ),
    ]


async def view_cart(session: AsyncSession, user_id: uuid.UUID) -> Cart:
    query = (
        select(models.Profile)
        .join(models.Cart, models.Cart.user_id == models.Profile.user_id)
        .where(models.Profile.user_id == user_id, models.Cart.closed_at.is_(None))
    )
    profile = (await session.execute(query)).scalar_one()
    return Cart(
        restaurant=None,
        items=[],
        total=0,
        prep_minutes=None,
        travel_minutes=None,
        eta_minutes=None,
        limits=Limits(
            diet=Diet(profile.diet),
            excluded_allergens=[Allergen(tag) for tag in profile.excluded_allergens],
            unverified_allergens=profile.unverified_allergens,
        ),
        warnings=_unverified_allergen_warnings(profile.unverified_allergens),
    )
