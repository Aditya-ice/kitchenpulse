"""
In-memory floor/table state — who's seated where, what course they're
currently waiting on, and how long that's been. Seeded from tables.json +
guests.json at import time. This is the mocked equivalent of a real
host-stand/table-management system (Toast, OpenTable, SevenRooms, etc.).

Table T9 is deliberately seeded already behind pace (28 minutes waiting on
mains) so the course-pacing demo has something real to flag immediately,
without needing to sit through 20+ real minutes first.
"""
from datetime import datetime, timedelta, timezone

from app import data_store

COURSE_ORDER = ["appetizer", "main", "dessert"]
NEXT_COURSE = {"appetizer": "main", "main": "dessert", "dessert": None}
PACING_THRESHOLD_MINUTES = 20


def _seed_state() -> dict[str, dict]:
    now = datetime.now(timezone.utc)
    state = {}
    for t in data_store.TABLES_SEED:
        table_id = t["table_id"]
        entry = {**t, "current_course": None, "course_started_at": None, "guest_name": None, "occasion": None}
        if t.get("status") == "occupied" and t.get("reservation_id"):
            guest = data_store.GUEST_BY_ID.get(t["reservation_id"])
            entry["guest_name"] = guest["guest_name"] if guest else None
            entry["party_size"] = guest["party_size"] if guest else None
            if table_id == "T9":
                entry["current_course"] = "main"
                entry["course_started_at"] = (now - timedelta(minutes=28)).isoformat()
            else:
                entry["current_course"] = "appetizer"
                entry["course_started_at"] = (now - timedelta(minutes=3)).isoformat()
        state[table_id] = entry
    return state


_STATE = _seed_state()


def get_table(table_id: str) -> dict | None:
    return _STATE.get(table_id)


def all_tables() -> list[dict]:
    return list(_STATE.values())


def list_open_tables(min_capacity: int = 1) -> list[dict]:
    return [t for t in _STATE.values() if t["status"] == "open" and t["capacity"] >= min_capacity]


def seat_party(table_id: str, guest_name: str, party_size: int, occasion: str | None = None, dietary: list[str] | None = None) -> dict | None:
    table = _STATE.get(table_id)
    if not table:
        return None
    table["status"] = "occupied"
    table["guest_name"] = guest_name
    table["party_size"] = party_size
    table["occasion"] = occasion
    table["dietary"] = dietary or []
    table["current_course"] = "appetizer"
    table["course_started_at"] = datetime.now(timezone.utc).isoformat()
    return table


def mark_course_served(table_id: str, served_course: str) -> dict | None:
    """Record that `served_course` just went out; the table is now waiting
    on whatever comes next."""
    table = _STATE.get(table_id)
    if not table:
        return None
    next_course = NEXT_COURSE.get(served_course, served_course)
    table["current_course"] = next_course
    table["course_started_at"] = datetime.now(timezone.utc).isoformat()
    return table


def elapsed_minutes(table_id: str) -> float | None:
    table = _STATE.get(table_id)
    if not table or not table.get("course_started_at"):
        return None
    started = datetime.fromisoformat(table["course_started_at"])
    return (datetime.now(timezone.utc) - started).total_seconds() / 60
