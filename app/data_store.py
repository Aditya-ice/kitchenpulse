"""
Single source of truth for the mock menu / guest / table data, loaded once
and shared by every module (processor, floor_store, dish_suggestions).
Kept separate from processor.py to avoid circular imports now that there
are several handler modules that all need the same underlying data.
"""
import json
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"

with open(DATA_DIR / "menu.json") as f:
    MENU = json.load(f)

with open(DATA_DIR / "guests.json") as f:
    GUESTS = json.load(f)

with open(DATA_DIR / "tables.json") as f:
    TABLES_SEED = json.load(f)

DISH_BY_ID = {d["id"]: d for d in MENU}
GUEST_BY_ID = {g["reservation_id"]: g for g in GUESTS}

ALL_INGREDIENTS = sorted({ing for d in MENU for ing in d["ingredients"]}, key=len, reverse=True)

# Dishes 86'd by a back-of-house shortage report. A shortage severe enough
# to make a dish literally impossible to plate removes it from here, which
# is what keeps the front-of-house dish-suggestion engine from recommending
# something the kitchen can no longer make.
_UNAVAILABLE_DISH_IDS: set[str] = set()


def mark_unavailable(dish_id: str) -> None:
    _UNAVAILABLE_DISH_IDS.add(dish_id)


def mark_available(dish_id: str) -> None:
    _UNAVAILABLE_DISH_IDS.discard(dish_id)


def is_available(dish_id: str) -> bool:
    return dish_id not in _UNAVAILABLE_DISH_IDS


def available_menu() -> list[dict]:
    return [d for d in MENU if is_available(d["id"])]


def unavailable_dish_ids() -> set[str]:
    return set(_UNAVAILABLE_DISH_IDS)
