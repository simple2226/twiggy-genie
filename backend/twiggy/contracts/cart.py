"""Cart schemas shared by the tools, the API and Genie (specs/00-contract.md, section 2)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Allergen(StrEnum):
    DAIRY = "dairy"
    EGG = "egg"
    FISH = "fish"
    GLUTEN = "gluten"
    PEANUT = "peanut"
    SHELLFISH = "shellfish"
    SOY = "soy"
    TREE_NUT = "tree_nut"


class Diet(StrEnum):
    JAIN = "jain"
    VEG = "veg"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class WarningCode(StrEnum):
    OUTSIDE_CITY = "OUTSIDE_CITY"
    UNVERIFIED_ALLERGEN = "UNVERIFIED_ALLERGEN"
    LIMIT_CONFLICT = "LIMIT_CONFLICT"
    RESTAURANT_CLOSED = "RESTAURANT_CLOSED"
    SECOND_CONFIRMATION = "SECOND_CONFIRMATION"


class CartWarning(BaseModel):
    code: WarningCode
    message: str
    dish_ids: list[str] = Field(default_factory=list[str])


class Limits(BaseModel):
    """Limits in force: the profile plus anything tighter from this call or the cart."""

    diet: Diet
    excluded_allergens: list[Allergen]
    unverified_allergens: list[str]


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool = Field(description="Whether it can take orders now.")
    open_hours: str = Field(description="Information only, for example 10:00-23:00.")
    distance_km: float
    travel_minutes: int
    travel_source: Literal["simulated"]


class Line(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int = Field(ge=1, le=50)
    line_total: int
    spice_level: int
    allergens: list[Allergen]
    allergen_status: Literal["listed", "none_listed"]


class Cart(BaseModel):
    restaurant: Restaurant | None = Field(description="Null when the cart is empty.")
    items: list[Line]
    total: int = Field(description="Sum of dish prices. There is no fee or tax.")
    prep_minutes: int | None
    travel_minutes: int | None
    eta_minutes: int | None
    limits: Limits
    warnings: list[CartWarning]
