"""Optional LLM intent extractor. Falls back to the Rust keyword classifier."""
from __future__ import annotations

import json

import requests

from app import config

SYSTEM = """You extract restaurant floor-ops intents from staff voice memos.
Return ONLY compact JSON with this shape:
{"intent":"seating|dish_suggestion|course_timing|shortage|allergen_flag|ticket_note|unclassified",
 "ingredient": string|null, "severity":"info|warning|critical"|null,
 "table_id":"T5"|null, "party_size": number|null, "occasion": string|null,
 "dietary": [string], "mood_tags": [string], "course":"appetizer|main|dessert"|null,
 "wait_minutes": number|null, "just_served": boolean, "note": string|null}

Rules:
- shortage: missing/low ingredients; severity critical if out/86/none left, warning if running low.
- seating: party of / table for N.
- course_timing: waiting on a course, or food just came out.
- dish_suggestion: recommend/want something with dietary or mood tags.
- allergen_flag: allergy mentioned for a table.
- ticket_note: explicit ticket/table note.
table_id must be like T5 when a table number is mentioned.
dietary tags: vegetarian, vegan, gluten_free, pescatarian. mood: light, rich.
"""


def extract_intent(transcript: str) -> dict | None:
    if config.NLU_MODE != "llm" or not config.OPENAI_API_KEY:
        return None
    try:
        resp = requests.post(
            f"{config.OPENAI_BASE_URL.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {config.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": config.LLM_MODEL,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": transcript},
                ],
            },
            timeout=20,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        if not isinstance(data, dict) or "intent" not in data:
            return None
        return data
    except Exception:  # noqa: BLE001
        return None
