"""Acceptance tests N1, N2, N3, N8 and N9 from specs/01-data.md."""

import pytest

from twiggy.core.vocabulary import normalise_allergens, normalise_city, normalise_diet


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Peanuts", ["peanut"]),
        ("tree nuts", ["tree_nut"]),
        ("tree-nut", ["tree_nut"]),
        ("TREE_NUT", ["tree_nut"]),
        ("Eggs", ["egg"]),
        ("soya", ["soy"]),
        ("shell fish", ["shellfish"]),
        ("Nuts", ["peanut", "tree_nut"]),
        ("allergic to nuts", ["peanut", "tree_nut"]),
        ("no peanuts", ["peanut"]),
        ("peanut butter", ["dairy", "peanut"]),
        ("soy sauce", ["soy"]),
        ("cashew nuts", ["tree_nut"]),
        ("cashew nut allergy", ["tree_nut"]),
        ("peanuts and eggs", ["egg", "peanut"]),
        ("dairy products", ["dairy"]),
        ("milk", ["dairy"]),
        ("Lactose", ["dairy"]),
        ("wheat", ["gluten"]),
        ("Prawns", ["shellfish"]),
        ("crab", ["shellfish"]),
        ("shrimp", ["shellfish"]),
        ("groundnuts", ["peanut"]),
        ("seafood", ["fish", "shellfish"]),
        ("Cashews", ["tree_nut"]),
        ("gluten-free", ["gluten"]),
        ("nut allergy", ["peanut", "tree_nut"]),
        ("sandwiches", ["gluten"]),
        ("milk/eggs & soy; fish", ["dairy", "egg", "fish", "soy"]),
        ("none", []),
        ("   ", []),
    ],
)
def test_known_allergens(text: str, expected: list[str]) -> None:
    result = normalise_allergens([text])
    assert result.known == expected
    assert result.unverified == []


@pytest.mark.parametrize(
    ("text", "known", "unverified"),
    [
        ("peanuts and mushrooms", ["peanut"], ["mushrooms"]),
        ("no mushrooms", [], ["mushrooms"]),
        ("dragonfruit", [], ["dragonfruit"]),
        # Whole words only: neither of these is a nut.
        ("coconut", [], ["coconut"]),
        ("doughnut", [], ["doughnut"]),
        ("मशरूम", [], ["मशरूम"]),
        # Text Postgres cannot store must not fail the request.
        ("mush\x00room\ud800", [], ["mushroom"]),
        ("x" * 100, [], ["x" * 40]),
    ],
)
def test_unverified_allergens(text: str, known: list[str], unverified: list[str]) -> None:
    result = normalise_allergens([text])
    assert result.known == known
    assert result.unverified == unverified


def test_several_entries_are_joined_without_duplicates() -> None:
    result = normalise_allergens(["Peanuts", "peanut", "kiwi", "Kiwi", "eggs"])
    assert result.known == ["egg", "peanut"]
    assert result.unverified == ["kiwi"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Non-Veg", "nonveg"),
        ("non-vegetarian", "nonveg"),
        ("VEG", "veg"),
        ("Vegetarian", "veg"),
        ("pure veg", "veg"),
        ("eggitarian", "eggetarian"),
        ("eggetarian", "eggetarian"),
        (" Jain ", "jain"),
        ("vegan", None),
        ("", None),
    ],
)
def test_diets(text: str, expected: str | None) -> None:
    assert normalise_diet(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("pune", "Pune"),
        ("  NEW   delhi ", "Delhi"),
        ("Bangalore", "Bengaluru"),
        ("Bombay", "Mumbai"),
        ("madras", "Chennai"),
        ("Hyderabad", "Hyderabad"),
        ("Paris", None),
    ],
)
def test_cities(text: str, expected: str | None) -> None:
    assert normalise_city(text) == expected
