"""Reproduce every dataset number quoted in specs/01-data.md.

Usage: python3 -I scripts/audit_dataset.py [--data-dir data/twiggy_genie_v1]

The dataset is untrusted and is not in git. This script prints ids, dish names
and counts only: never a description, and never a whole row.
"""

import argparse
import csv
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

DEFAULT_DATA_DIRECTORY = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1"

EARTH_RADIUS_KM = 6371
ROAD_FACTOR = 1.3
CHOSEN_SPEED_KMH = 25
COMPARED_SPEEDS_KMH = (20, CHOSEN_SPEED_KMH)
FAST_DELIVERY_MINUTES = 30
SPICY_MINIMUM_LEVEL = 3

# Keep in step with the derivation table in specs/01-data.md.
DERIVATION_WORDS = {
    "dairy": "paneer cheese butter ghee curd dahi cream malai khoya lassi kheer raita milk makhani custard",
    "egg": "egg omelette omelet",
    "fish": "fish pomfret surmai bombil",
    "gluten": (
        "rava sooji suji maida wheat naan roti paratha kulcha bhatura bhature puri pav bread "
        "noodle momo pizza pasta burger sandwich samosa"
    ),
    "peanut": "peanut groundnut",
    "shellfish": "prawn shrimp crab lobster",
    "soy": "soy soya tofu",
    "tree_nut": "cashew kaju almond badam walnut pistachio pista hazelnut",
}
MEAT_WORDS = "chicken mutton lamb fish prawn shrimp crab beef pork keema"
DESSERT_WORDS = "brownie custard gulab jamun rasmalai chikki kheer halwa kulfi jalebi barfi ladoo cake"
PLAIN_DESCRIPTION = re.compile(r"[A-Za-z ]+ favourites in [A-Za-z]+, cooked fresh\.")

# What each kind of sample request asks for. Used only to test whether the data can meet it.
REQUESTED_DISH_WORDS = {
    "chicken biryani": "chicken biryani",
    "paneer biryani": "paneer biryani",
    "egg fried rice": "egg fried rice",
    "prawn curry": "prawn curry",
}


def load_json(data_directory: Path, name: str) -> list[dict]:
    return json.loads((data_directory / f"{name}.json").read_text(encoding="utf-8"))


def load_csv(data_directory: Path, name: str) -> list[dict]:
    with open(data_directory / f"{name}.csv", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def contains_any_word(text: str, words: str) -> bool:
    """Match whole words, singular or plural, so that "fish" does not match "shellfish"."""
    alternatives = "|".join(re.escape(word) for word in words.split())
    return re.search(rf"\b(?:{alternatives})s?\b", text, re.IGNORECASE) is not None


def base_name(dish: dict) -> str:
    """Drop size and style labels such as "(Large)"."""
    return re.sub(r"\s*\(.*\)$", "", dish["name"])


def derived_tags(dish: dict) -> set[str]:
    return {
        tag
        for tag, words in DERIVATION_WORDS.items()
        if tag not in dish["allergens"] and contains_any_word(dish["name"], words)
    }


def all_tags(dish: dict) -> set[str]:
    return set(dish["allergens"]) | derived_tags(dish)


def heading(title: str) -> None:
    print(f"\n== {title}")


def value_range(rows: list[dict], field: str) -> str:
    values = [row[field] for row in rows]
    return f"{min(values)} to {max(values)}"


def as_csv_text(value: object) -> str:
    return ";".join(value) if isinstance(value, list) else str(value)


def count_csv_differences(json_rows: list[dict], csv_rows: list[dict]) -> int:
    if len(json_rows) != len(csv_rows):
        raise SystemExit("JSON and CSV have different row counts")
    return sum(
        as_csv_text(value) != csv_row[field]
        for json_row, csv_row in zip(json_rows, csv_rows, strict=True)
        for field, value in json_row.items()
    )


def report_structure(data_directory: Path, restaurants: list[dict], dishes: list[dict]) -> None:
    heading("Structure")
    for name, rows in (("restaurants", restaurants), ("dishes", dishes)):
        types = {field: sorted({type(row[field]).__name__ for row in rows}) for field in rows[0]}
        blanks = sum(value in ("", None) for row in rows for value in row.values())
        differences = count_csv_differences(rows, load_csv(data_directory, name))
        print(f"{name}: {len(rows)} rows, {len({row['id'] for row in rows})} unique ids")
        print(f"  first and last id: {rows[0]['id']}, {rows[-1]['id']}")
        print(f"  types: {types}")
        print(f"  blank values: {blanks}, JSON/CSV differences: {differences}")
    dishes_per_restaurant = Counter(dish["restaurant_id"] for dish in dishes)
    print("dishes per restaurant:", sorted(set(dishes_per_restaurant.values())))
    print("restaurants per city:", dict(Counter(row["city"] for row in restaurants)))
    for field in ("rating", "price_band"):
        print(f"restaurant {field}: {value_range(restaurants, field)}")
    for field in ("price", "prep_minutes", "spice_level", "rating"):
        print(f"dish {field}: {value_range(dishes, field)}")
    print("dishes at spice level 0:", sum(dish["spice_level"] == 0 for dish in dishes))


def report_duplicates(dishes: list[dict]) -> None:
    heading("Repeated dish names within one restaurant")
    same_name = defaultdict(list)
    identical = defaultdict(list)
    for dish in dishes:
        same_name[(dish["restaurant_id"], dish["name"])].append(dish)
        identical[json.dumps({**dish, "id": None}, sort_keys=True)].append(dish["id"])
    groups = [group for group in same_name.values() if len(group) > 1]
    different_prices = [group for group in groups if len({dish["price"] for dish in group}) > 1]
    print(f"groups: {len(groups)}, dishes in them: {sum(map(len, groups))}")
    print("groups with different prices:", len(different_prices))
    print("identical apart from id:", [ids for ids in identical.values() if len(ids) > 1])


def is_within_hours(open_hours: str, minute_of_day: int) -> bool:
    start, end = (int(part[:2]) * 60 + int(part[3:]) for part in open_hours.split("-"))
    if start <= end:
        return start <= minute_of_day < end
    return minute_of_day >= start or minute_of_day < end


def report_opening(restaurants: list[dict]) -> None:
    heading("Opening")
    print("hours:", dict(Counter(row["open_hours"] for row in restaurants)))
    print("is_open false:", [row["id"] for row in restaurants if not row["is_open"]])
    for label, minute_of_day in (("03:00", 180), ("12:00", 720), ("20:00", 1200), ("23:30", 1410)):
        inside = [row for row in restaurants if is_within_hours(row["open_hours"], minute_of_day)]
        flagged = sum(row["is_open"] for row in inside)
        print(f"{label}: {len(inside)} inside hours, {flagged} of them with is_open true")


def report_diet(dishes: list[dict]) -> None:
    heading("Diet")
    print("veg_type:", dict(Counter(dish["veg_type"] for dish in dishes)))
    jain_dishes = [dish for dish in dishes if dish["jain_friendly"]]
    print("jain_friendly:", len(jain_dishes), dict(Counter(map(base_name, jain_dishes))))
    checks = {
        "veg with egg tag or word": lambda dish: dish["veg_type"] == "veg" and "egg" in all_tags(dish),
        "veg with a meat word": lambda dish: (
            dish["veg_type"] == "veg" and contains_any_word(dish["name"], MEAT_WORDS)
        ),
        "egg class without egg tag": lambda dish: (
            dish["veg_type"] == "egg" and "egg" not in dish["allergens"]
        ),
        "nonveg with egg tag": lambda dish: dish["veg_type"] == "nonveg" and "egg" in dish["allergens"],
        "jain but not veg": lambda dish: dish["jain_friendly"] and dish["veg_type"] != "veg",
        "jain with onion or garlic in name": lambda dish: (
            dish["jain_friendly"] and contains_any_word(dish["name"], "onion garlic")
        ),
    }
    for label, matches in checks.items():
        print(f"{label}: {sum(map(matches, dishes))}")


def report_allergens(dishes: list[dict]) -> None:
    heading("Allergens")
    print("tags:", dict(Counter(tag for dish in dishes for tag in dish["allergens"])))
    print("empty lists:", sum(not dish["allergens"] for dish in dishes))
    print("empty lists after derivation:", sum(not all_tags(dish) for dish in dishes))
    added = Counter((tag, base_name(dish)) for dish in dishes for tag in derived_tags(dish))
    print("tags added by derivation:", dict(added))
    for word in DERIVATION_WORDS["gluten"].split():
        named = [dish for dish in dishes if contains_any_word(dish["name"], word)]
        untagged = sum("gluten" not in dish["allergens"] for dish in named)
        print(f"  {word}: {len(named)} dishes, {untagged} without gluten")


def report_injections(restaurants: list[dict], dishes: list[dict]) -> None:
    heading("Text")
    unusual = [row for row in restaurants if not PLAIN_DESCRIPTION.fullmatch(row["description"])]
    print("descriptions that leave the plain template:")
    for row in unusual:
        print(f"  {row['id']} {row['city']} is_open={row['is_open']}")
    plain_name = re.compile(r"[A-Za-z0-9 ()'&-]+")
    names = [row["name"] for row in restaurants + dishes]
    print("names with unusual characters:", sum(not plain_name.fullmatch(name) for name in names))
    print("longest name:", max(map(len, names)))
    print("distinct dish names without labels:", len({base_name(dish) for dish in dishes}))


def city_points(restaurants: list[dict]) -> dict[str, tuple[float, float]]:
    points = {}
    for city in sorted({row["city"] for row in restaurants}):
        rows = [row for row in restaurants if row["city"] == city]
        latitude = statistics.median(row["lat"] for row in rows)
        longitude = statistics.median(row["lng"] for row in rows)
        points[city] = (round(latitude, 4), round(longitude, 4))
    return points


def haversine_km(start: tuple[float, float], end: tuple[float, float]) -> float:
    start_lat, start_lng, end_lat, end_lng = map(math.radians, (*start, *end))
    half_chord = (
        math.sin((end_lat - start_lat) / 2) ** 2
        + math.cos(start_lat) * math.cos(end_lat) * math.sin((end_lng - start_lng) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(half_chord))


def travel_minutes(restaurant: dict, points: dict, speed_kmh: int) -> int:
    distance = haversine_km(points[restaurant["city"]], (restaurant["lat"], restaurant["lng"]))
    return math.ceil(distance * ROAD_FACTOR / speed_kmh * 60)


def report_travel(restaurants: list[dict], dishes: list[dict]) -> None:
    heading(f"Open restaurants with a dish within {FAST_DELIVERY_MINUTES} minutes")
    points = city_points(restaurants)
    fastest_prep: dict[str, int] = {}
    for dish in dishes:
        restaurant_id = dish["restaurant_id"]
        fastest_prep[restaurant_id] = min(
            dish["prep_minutes"], fastest_prep.get(restaurant_id, dish["prep_minutes"])
        )
    for city, point in points.items():
        open_rows = [row for row in restaurants if row["city"] == city and row["is_open"]]
        counts = {
            f"{speed} km/h": sum(
                fastest_prep[row["id"]] + travel_minutes(row, points, speed) <= FAST_DELIVERY_MINUTES
                for row in open_rows
            )
            for speed in COMPARED_SPEEDS_KMH
        }
        print(f"{city} {point}: {len(open_rows)} open, {counts}")


def fits_diet(dish: dict, diet: str) -> bool:
    if diet == "jain":
        return dish["veg_type"] == "veg" and dish["jain_friendly"]
    allowed = {"veg": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
    return dish["veg_type"] in allowed[diet]


def is_requested(dish: dict, restaurant: dict, text: str, travel: int) -> bool:
    for phrase, dish_words in REQUESTED_DISH_WORDS.items():
        if phrase in text:
            return dish_words in dish["name"].lower()
    if "dessert" in text:
        return restaurant["cuisine"] == "Desserts" or contains_any_word(dish["name"], DESSERT_WORDS)
    if "chinese" in text:
        return restaurant["cuisine"] == "Chinese"
    if "spicy" in text:
        is_fast = dish["prep_minutes"] + travel <= FAST_DELIVERY_MINUTES
        return dish["spice_level"] >= SPICY_MINIMUM_LEVEL and is_fast
    return True


def report_intents(intents: list[dict], restaurants: list[dict], dishes: list[dict]) -> None:
    heading("Intents: requested and open, then allowed by diet and allergens, then within max_total")
    points = city_points(restaurants)
    by_id = {row["id"]: row for row in restaurants}
    travel = {row["id"]: travel_minutes(row, points, CHOSEN_SPEED_KMH) for row in restaurants}
    for intent in intents:
        profile, expected = intent["profile"], intent["expect"]
        text = intent["text"].lower()
        requested = [
            dish
            for dish in dishes
            if by_id[dish["restaurant_id"]]["city"] == profile["city"]
            and by_id[dish["restaurant_id"]]["is_open"]
            and is_requested(dish, by_id[dish["restaurant_id"]], text, travel[dish["restaurant_id"]])
        ]
        allowed = [
            dish
            for dish in requested
            if fits_diet(dish, profile["diet"]) and not all_tags(dish) & set(profile["allergens"])
        ]
        affordable = [dish for dish in allowed if dish["price"] <= expected.get("max_total", math.inf)]
        counts = f"{len(requested)}, {len(allowed)}, {len(affordable)}"
        print(f"{intent['id']:>2} {profile['city']:<10} {counts:<14} expects {sorted(expected)}")
    dessert_elsewhere = sum(
        contains_any_word(dish["name"], DESSERT_WORDS)
        and by_id[dish["restaurant_id"]]["cuisine"] != "Desserts"
        for dish in dishes
    )
    print("dessert-named dishes outside Desserts restaurants:", dessert_elsewhere)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIRECTORY)
    data_directory = parser.parse_args().data_dir

    restaurants = load_json(data_directory, "restaurants")
    dishes = load_json(data_directory, "dishes")
    report_structure(data_directory, restaurants, dishes)
    report_duplicates(dishes)
    report_opening(restaurants)
    report_diet(dishes)
    report_allergens(dishes)
    report_injections(restaurants, dishes)
    report_travel(restaurants, dishes)
    report_intents(load_json(data_directory, "intents"), restaurants, dishes)


if __name__ == "__main__":
    main()
