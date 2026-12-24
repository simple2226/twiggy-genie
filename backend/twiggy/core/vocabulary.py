"""Turns what people type into known diets, cities and allergen tags (specs/01-data.md, section 3).

When unsure, allergen matching excludes more rather than less.
"""

import re
import unicodedata
from collections.abc import Iterable
from typing import Final, NamedTuple

from twiggy.contracts.cart import Allergen, Diet

Tags = frozenset[Allergen]

ALLERGEN_WORDS: Final[dict[Allergen, str]] = {
    Allergen.DAIRY: (
        "paneer cheese butter ghee curd dahi cream malai khoya lassi kheer raita milk makhani "
        "custard"
    ),
    Allergen.EGG: "egg omelette omelet",
    Allergen.FISH: "fish pomfret surmai bombil",
    Allergen.GLUTEN: (
        "rava sooji suji maida wheat naan roti paratha kulcha bhatura bhature puri pav bread "
        "noodle momo pizza pasta burger sandwich samosa"
    ),
    Allergen.PEANUT: "peanut groundnut",
    Allergen.SHELLFISH: "prawn shrimp crab lobster",
    Allergen.SOY: "soy soya tofu",
    Allergen.TREE_NUT: "cashew kaju almond badam walnut pistachio pista hazelnut",
}
INPUT_ALIASES: Final[dict[str, Tags]] = {
    "nut": frozenset({Allergen.PEANUT, Allergen.TREE_NUT}),
    "lactose": frozenset({Allergen.DAIRY}),
    "seafood": frozenset({Allergen.FISH, Allergen.SHELLFISH}),
}
DIET_NAMES: Final[dict[str, Diet]] = {
    "jain": Diet.JAIN,
    "veg": Diet.VEG,
    "vegetarian": Diet.VEG,
    "pureveg": Diet.VEG,
    "eggetarian": Diet.EGGETARIAN,
    "eggitarian": Diet.EGGETARIAN,
    "nonveg": Diet.NONVEG,
    "nonvegetarian": Diet.NONVEG,
}
CITY_NAMES: Final[dict[str, str]] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "chennai": "Chennai",
    "madras": "Chennai",
    "delhi": "Delhi",
    "newdelhi": "Delhi",
    "hyderabad": "Hyderabad",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "pune": "Pune",
}
IGNORED_WORDS: Final = frozenset(
    {"no", "not", "without", "any", "allergic", "allergy", "allergies", "to", "free"}
    | {"product", "products", "i", "am", "have", "a", "an", "the", "of", "my", "please"}
    | {"none", "nothing", "nil", "na"}
)

LONGEST_RUN: Final = 3
MAXIMUM_UNVERIFIED_LENGTH: Final = 40
SEPARATORS = re.compile(r"[,/&;]|\b(?:and|or)\b")
# Spaces and ASCII punctuation. Not \W, which would split Hindi words at their vowel signs.
WORD_BREAKS = re.compile(r"[\s!-/:-@\[-`{-~]+")
NUT_WORDS: Final = frozenset({"nut", "nuts"})


class NormalisedAllergens(NamedTuple):
    known: list[Allergen]
    unverified: list[str]


def _known_allergen_words() -> dict[str, Tags]:
    words = {tag.value.replace("_", ""): frozenset({tag}) for tag in Allergen}
    for tag, listed_words in ALLERGEN_WORDS.items():
        words |= {word: frozenset({tag}) for word in listed_words.split()}
    return words | INPUT_ALIASES


KNOWN_ALLERGEN_WORDS: Final = _known_allergen_words()


def _clean(text: str) -> str:
    """Lower-case text without control, invisible or unpaired characters."""
    normalised = unicodedata.normalize("NFKC", text).lower()
    visible = (
        character
        for character in normalised
        if character.isspace() or unicodedata.category(character) not in {"Cc", "Cf", "Cs"}
    )
    return "".join(visible)


def _key(text: str) -> str:
    return re.sub(r"[\s\-_]+", "", _clean(text))


def _look_up_allergen(phrase: str) -> Tags | None:
    key = _key(phrase)
    without_suffix = key.removesuffix("allergy").removesuffix("free")
    singulars = [without_suffix.removesuffix(ending) for ending in ("es", "s")]
    for candidate in (key, without_suffix, *singulars):
        if candidate in KNOWN_ALLERGEN_WORDS:
            return KNOWN_ALLERGEN_WORDS[candidate]
    return None


def _is_specific_nut(words: list[str], tags: Tags) -> bool:
    is_nut = tags <= INPUT_ALIASES["nut"]
    return len(words) == 1 and is_nut and words[0] not in NUT_WORDS


def _find_known_words(words: list[str]) -> Tags:
    """Every tag named inside a phrase, reading left to right and trying long runs first."""
    found: Tags = frozenset()
    position = 0
    while position < len(words):
        for length in range(LONGEST_RUN, 0, -1):
            run = words[position : position + length]
            tags = _look_up_allergen("".join(run))
            if tags is None:
                continue
            found |= tags
            position += len(run)
            # "cashew nuts" means cashews only, so the general word is skipped.
            if _is_specific_nut(run, tags) and words[position : position + 1] in (
                ["nut"],
                ["nuts"],
            ):
                position += 1
            break
        else:
            position += 1
    return found


def normalise_allergens(entries: Iterable[str]) -> NormalisedAllergens:
    known: set[Allergen] = set()
    unverified: list[str] = []
    for entry in entries:
        for part in SEPARATORS.split(_clean(entry)):
            words = [word for word in WORD_BREAKS.split(part) if word]
            tags = _look_up_allergen(part) or _find_known_words(words)
            if tags:
                known |= tags
                continue
            remaining = " ".join(word for word in words if word not in IGNORED_WORDS)
            remaining = remaining[:MAXIMUM_UNVERIFIED_LENGTH].strip()
            if remaining and remaining not in unverified:
                unverified.append(remaining)
    return NormalisedAllergens(sorted(known), unverified)


def normalise_diet(text: str) -> Diet | None:
    return DIET_NAMES.get(_key(text))


def normalise_city(text: str) -> str | None:
    return CITY_NAMES.get(_key(text))
