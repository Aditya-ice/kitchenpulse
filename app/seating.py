"""Seating engine — picks the best open table for an incoming party."""
from app import floor_store

CELEBRATION_WORDS = {"anniversary", "birthday", "celebration"}


def find_best_table(party_size: int, occasion: str | None = None) -> dict | None:
    candidates = floor_store.list_open_tables(min_capacity=party_size)
    if not candidates:
        return None

    def sort_key(t: dict):
        # Least wasteful capacity first...
        waste = t["capacity"] - party_size
        # ...but nudge celebratory parties toward patio/private if it's a close call.
        section_bonus = 0
        if occasion in CELEBRATION_WORDS and t["section"] in ("patio", "private"):
            section_bonus = -1
        return (waste, section_bonus)

    candidates.sort(key=sort_key)
    return candidates[0]
