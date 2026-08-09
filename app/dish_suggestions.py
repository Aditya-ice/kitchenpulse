"""Dish-suggestion engine — filters the (available) menu by dietary/mood
tags and enriches the top pick with a real-time pairing idea from Tavily."""
from app import data_store
from app.integrations import tavily_client

DIETARY_TAGS = {"vegetarian", "vegan", "gluten_free", "pescatarian"}
MOOD_TAGS = {"light", "rich"}


def suggest_dishes(dietary_tags: list[str] | None = None, mood_tags: list[str] | None = None, course: str | None = None, limit: int = 3) -> list[dict]:
    dietary_tags = dietary_tags or []
    mood_tags = mood_tags or []
    wanted = set(dietary_tags) | set(mood_tags)

    candidates = data_store.available_menu()
    if course:
        candidates = [d for d in candidates if d["course"] == course]

    if wanted:
        strict = [d for d in candidates if wanted.issubset(set(d["tags"]))]
        if strict:
            candidates = strict
        else:
            # Relax to "matches at least one requested tag" rather than return nothing.
            candidates = [d for d in candidates if wanted & set(d["tags"])]

    return candidates[:limit]


def enrich_with_pairing(dish_name: str) -> dict:
    return tavily_client.suggest_pairing(dish_name)
