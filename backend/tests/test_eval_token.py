"""Acceptance tests A3 to A6 from specs/00-contract.md, and how tokens are stored."""

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.helpers import EXAMPLE_PROFILE, create_token, request_eval_token, view_cart
from twiggy.core.models import ApiToken, Profile


def hash_of(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def stored_profile(session: AsyncSession, token: str) -> Profile:
    query = (
        select(Profile)
        .join(ApiToken, ApiToken.user_id == Profile.user_id)
        .where(ApiToken.token_hash == hash_of(token))
    )
    return (await session.execute(query)).scalar_one()


async def test_example_profile_gives_a_working_token(server_url: str) -> None:
    response = request_eval_token(server_url, EXAMPLE_PROFILE)
    assert response.status_code == 200
    assert list(response.json()) == ["token"]
    assert response.json()["token"].startswith("twg_")
    assert (await view_cart(server_url, response.json()["token"]))["total"] == 0


@pytest.mark.parametrize(
    "profile",
    [
        {"diet": "veg", "allergens": ["egg"], "city": "Pune"},
        {"diet": "jain", "allergens": [], "city": "delhi", "budget": None},
        {"diet": "eggetarian", "city": "Mumbai", "budget": 500},
        {"diet": "nonveg", "city": "Chennai", "surprise": {"nested": True}},
        {"diet": "nonveg", "city": "Chennai", "budget": 10**30},
    ],
    ids=["no budget", "null budget", "no allergens", "extra field", "huge budget"],
)
def test_accepted_profiles(server_url: str, profile: dict[str, Any]) -> None:
    assert request_eval_token(server_url, profile).status_code == 200


async def test_allergens_are_normalised(server_url: str, session: AsyncSession) -> None:
    allergens = ["Peanuts", "tree nuts", "dragonfruit", " "]
    token = create_token(server_url, allergens=allergens, city="Bangalore")
    profile = await stored_profile(session, token)
    assert profile.excluded_allergens == ["peanut", "tree_nut"]
    assert profile.unverified_allergens == ["dragonfruit"]
    assert profile.address == "Default delivery point, Bengaluru"
    assert (profile.latitude, profile.longitude) == (12.9619, 77.5959)

    cart = await view_cart(server_url, token)
    assert cart["limits"]["excluded_allergens"] == ["peanut", "tree_nut"]
    assert cart["limits"]["unverified_allergens"] == ["dragonfruit"]
    codes = [warning["code"] for warning in cart["warnings"]]
    assert codes == ["UNVERIFIED_ALLERGEN", "SECOND_CONFIRMATION"]


@pytest.mark.parametrize(
    ("changes", "field", "allowed_part"),
    [
        ({"diet": "vegan"}, "diet", "eggetarian"),
        ({"diet": 5}, "diet", "eggetarian"),
        ({"city": "Paris"}, "city", "Bengaluru"),
        ({"city": None}, "city", "Bengaluru"),
        ({"budget": 0}, "budget", "1"),
        ({"budget": "500"}, "budget", "1"),
        ({"budget": True}, "budget", "1"),
        ({"allergens": "peanut"}, "allergens", "50"),
        ({"allergens": ["x"] * 51}, "allergens", "50"),
        ({"allergens": [1]}, "allergens.0", "50"),
    ],
)
def test_bad_profile_names_the_field(
    server_url: str, changes: dict[str, Any], field: str, allowed_part: str
) -> None:
    response = request_eval_token(server_url, EXAMPLE_PROFILE | changes)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "INVALID_INPUT"
    assert body["details"]["field"] == field
    assert allowed_part in str(body["details"]["allowed"])
    assert body["message"] and body["next_step"]


def test_missing_field_and_broken_json(server_url: str) -> None:
    missing = request_eval_token(server_url, {"diet": "veg"})
    assert (missing.status_code, missing.json()["details"]["field"]) == (422, "city")
    not_an_object = request_eval_token(server_url, ["veg"])
    assert (not_an_object.status_code, not_an_object.json()["code"]) == (422, "INVALID_INPUT")


async def test_only_a_hash_is_stored(server_url: str, session: AsyncSession) -> None:
    token = create_token(server_url)
    row = (
        await session.execute(select(ApiToken).where(ApiToken.token_hash == hash_of(token)))
    ).scalar_one()
    lifetime = row.expires_at - datetime.now(UTC)
    assert timedelta(days=29, hours=23) < lifetime <= timedelta(days=30)

    for table in ("users", "profiles", "api_tokens", "carts"):
        rows = (await session.execute(text(f"SELECT t::text FROM {table} t"))).scalars()  # noqa: S608
        assert not any(token in row_text for row_text in rows)


def test_rate_limit(server_url: str) -> None:
    statuses = [
        request_eval_token(server_url, {}, client_ip="203.0.113.9").status_code for _ in range(60)
    ]
    assert set(statuses) == {422}
    refused = request_eval_token(server_url, EXAMPLE_PROFILE, client_ip="203.0.113.9")
    assert refused.status_code == 429
    assert 1 <= int(refused.headers["retry-after"]) <= 60
    assert refused.json()["code"] == "RATE_LIMITED"
    other = request_eval_token(server_url, EXAMPLE_PROFILE, client_ip="203.0.113.10")
    assert other.status_code == 200
