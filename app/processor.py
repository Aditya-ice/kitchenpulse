"""
Intent router + card builders. KitchenPulse listens for four kinds of
front-of-house / back-of-house voice memos:

  1. seating        — "table for 4, celebrating an anniversary"
  2. dish_suggestion — "table 5 wants something light and gluten free"
  3. course_timing   — "table 9 has been waiting 25 minutes on their mains"
  4. shortage        — "we're running low on carrots"           (back-of-house,
                        kept from the original build — it now also 86's
                        dishes so the suggestion engine never recommends
                        something the kitchen can't make)

Extraction is deliberately rule-based/keyword-driven rather than an LLM
call — fast, free, and 100% predictable live on a demo stage. See the
architecture doc for the reasoning and the natural upgrade path.
"""
import re
import uuid
from datetime import datetime, timezone

from app import config, data_store, dish_suggestions, floor_store, seating, timing
from app.integrations import elevenlabs_client, stay22_client, tavily_client

# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

CRITICAL_PHRASES = ["out of", "86", "ran out", "completely out", "none left", "zero left"]
WARNING_PHRASES = ["running low", "almost out", "low on", "getting low", "down to"]

JUST_SERVED_KEYWORDS = ["just got", "just came out", "just served", "ready for"]
# Deliberately narrow to waiting/timing language, not bare course names —
# "recommend a rich dessert at table 5" should classify as a dish
# suggestion, not a pacing check, even though it mentions "table" + "dessert."
TIMING_ONLY_KEYWORDS = ["waiting", "still waiting", "how long"]
SUGGESTION_KEYWORDS = [
    "recommend", "suggest", "wants something", "want something", "allergic",
    "allergy", "pairing", "what goes well", "what pairs", "gluten free",
    "vegetarian", "vegan", "pescatarian",
]
CELEBRATION_WORDS = ["anniversary", "birthday", "celebration", "celebrating"]

TAG_SYNONYMS = {
    "gluten free": "gluten_free",
    "gluten-free": "gluten_free",
    "vegetarian": "vegetarian",
    "veggie": "vegetarian",
    "vegan": "vegan",
    "pescatarian": "pescatarian",
    "something light": "light",
    "light": "light",
    "rich": "rich",
    "decadent": "rich",
    "indulgent": "rich",
}


def extract_shortage_signal(text: str) -> dict:
    ingredient = None
    for ing in data_store.ALL_INGREDIENTS:
        # Allow a trailing "s"/"es" so plural mentions ("carrots", "tomatoes")
        # still match the singular ingredient name in the recipe graph.
        if re.search(rf"\b{re.escape(ing)}(?:es|s)?\b", text):
            ingredient = ing
            break

    severity = "info"
    if any(p in text for p in CRITICAL_PHRASES):
        severity = "critical"
    elif any(p in text for p in WARNING_PHRASES):
        severity = "warning"

    return {"ingredient": ingredient, "severity": severity}


def parse_table_ref(text: str) -> str | None:
    match = re.search(r"table\s*#?\s*(\d+)", text)
    return f"T{match.group(1)}" if match else None


def parse_party_size(text: str) -> int | None:
    match = re.search(r"(?:table for|party of|group of)\s*(\d+)", text)
    return int(match.group(1)) if match else None


def parse_wait_minutes(text: str) -> float | None:
    match = re.search(r"(\d+)\s*(?:minutes|mins|min)\b", text)
    return float(match.group(1)) if match else None


def parse_occasion(text: str) -> str | None:
    for word in CELEBRATION_WORDS:
        if word in text:
            return "anniversary" if word == "anniversary" else ("birthday" if word == "birthday" else "celebration")
    return None


def parse_tags(text: str) -> set[str]:
    return {tag for phrase, tag in TAG_SYNONYMS.items() if phrase in text}


# ---------------------------------------------------------------------------
# Intent classification
# ---------------------------------------------------------------------------

def classify_intent(text: str) -> str:
    signal = extract_shortage_signal(text)
    if signal["ingredient"] and signal["severity"] in ("critical", "warning"):
        return "shortage"

    if parse_party_size(text) is not None:
        return "seating"

    table_ref = parse_table_ref(text)
    is_timing_signal = (
        any(k in text for k in JUST_SERVED_KEYWORDS)
        or any(k in text for k in TIMING_ONLY_KEYWORDS)
        or parse_wait_minutes(text) is not None
    )
    if table_ref and is_timing_signal:
        return "course_timing"

    if any(k in text for k in SUGGESTION_KEYWORDS):
        return "dish_suggestion"

    return "unclassified"


# ---------------------------------------------------------------------------
# Card skeleton
# ---------------------------------------------------------------------------

def _base_card(type_: str, transcript: str, transcript_source: str, severity: str, title: str) -> dict:
    return {
        "id": str(uuid.uuid4())[:8],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "open",
        "type": type_,
        "title": title,
        "severity": severity,
        "transcript": transcript,
        "transcript_source": transcript_source,
        "details": {},
        "suggestions": [],
        "nearby_options": None,
    }


# ---------------------------------------------------------------------------
# Shortage (back-of-house — feeds the dish-suggestion engine's availability)
# ---------------------------------------------------------------------------

def build_shortage_card(transcript: str, transcript_source: str) -> dict:
    text = transcript.lower()
    signal = extract_shortage_signal(text)
    ingredient, severity = signal["ingredient"], signal["severity"]

    affected_dishes = [d for d in data_store.MENU if ingredient in d["ingredients"]] if ingredient else []
    affected_dish_ids = {d["id"] for d in affected_dishes}
    affected_guests = []
    for guest in data_store.GUESTS:
        portions = sum(1 for d in guest["pre_ordered_dishes"] if d in affected_dish_ids)
        if portions > 0:
            affected_guests.append({**guest, "affected_portions": portions})

    if severity == "critical":
        for d in affected_dishes:
            data_store.mark_unavailable(d["id"])

    escalated = severity == "critical" or sum(g["affected_portions"] for g in affected_guests) >= config.PORTION_ESCALATION_THRESHOLD or any(g.get("vip") for g in affected_guests)

    card = _base_card("shortage", transcript, transcript_source, severity, f"Shortage: {ingredient or 'unrecognized item'}")
    card["details"] = {
        "ingredient": ingredient,
        "affected_dishes": [{"id": d["id"], "name": d["name"]} for d in affected_dishes],
        "affected_guests": [
            {
                "reservation_id": g["reservation_id"], "guest_name": g["guest_name"], "table": g["table"],
                "room": g.get("room"), "vip": g.get("vip", False), "affected_portions": g["affected_portions"],
            }
            for g in affected_guests
        ],
        "dishes_86d": severity == "critical",
    }
    if ingredient and affected_dishes:
        sub = tavily_client.find_substitute(ingredient, affected_dishes[0]["name"])
        card["suggestions"] = [{"label": sub["suggestion"], "source": sub["source"]}]
    if escalated:
        card["nearby_options"] = stay22_client.nearby_options()
    return card


# ---------------------------------------------------------------------------
# Seating
# ---------------------------------------------------------------------------

def build_seating_card(transcript: str, transcript_source: str) -> dict:
    text = transcript.lower()
    party_size = parse_party_size(text) or 2
    occasion = parse_occasion(text)
    dietary = sorted(parse_tags(text) & dish_suggestions.DIETARY_TAGS)

    table = seating.find_best_table(party_size, occasion=occasion)
    severity = "info" if table else "critical"
    title = f"Seat party of {party_size}" + (f" — {occasion}" if occasion else "")
    card = _base_card("seating", transcript, transcript_source, severity, title)
    card["details"] = {"party_size": party_size, "occasion": occasion, "dietary": dietary, "assigned_table": None}

    if table:
        floor_store.seat_party(table["table_id"], guest_name="Walk-in", party_size=party_size, occasion=occasion, dietary=dietary)
        card["details"]["assigned_table"] = {"table_id": table["table_id"], "section": table["section"], "capacity": table["capacity"]}
        if occasion:
            celebratory = dish_suggestions.suggest_dishes(mood_tags=["rich"], course="dessert", limit=1)
            if celebratory:
                pairing = dish_suggestions.enrich_with_pairing(celebratory[0]["name"])
                card["suggestions"].append({
                    "label": f"For the {occasion}, consider comping or highlighting: {celebratory[0]['name']}",
                    "detail": pairing["suggestion"],
                    "source": pairing["source"],
                })
    else:
        card["nearby_options"] = stay22_client.nearby_options()

    return card


# ---------------------------------------------------------------------------
# Course timing / pacing
# ---------------------------------------------------------------------------

def build_course_timing_card(transcript: str, transcript_source: str) -> dict:
    text = transcript.lower()
    table_ref = parse_table_ref(text)

    if not table_ref or not floor_store.get_table(table_ref):
        card = _base_card("course_timing", transcript, transcript_source, "info", "Couldn't identify a seated table")
        card["details"] = {"table_id": table_ref}
        return card

    if any(k in text for k in JUST_SERVED_KEYWORDS):
        served_course = floor_store.get_table(table_ref).get("current_course") or "appetizer"
        floor_store.mark_course_served(table_ref, served_course)
        table = floor_store.get_table(table_ref)
        card = _base_card("course_timing", transcript, transcript_source, "info", f"Table {table_ref}: {served_course} served, timer reset")
        card["details"] = {
            "table_id": table_ref, "guest_name": table.get("guest_name"),
            "current_course": table.get("current_course"), "elapsed_minutes": 0, "pacing_alert": False,
        }
        return card

    reported_minutes = parse_wait_minutes(text)
    result = timing.check_pacing(table_ref, reported_minutes=reported_minutes)
    severity = "critical" if result["pacing_alert"] else "info"
    card = _base_card("course_timing", transcript, transcript_source, severity, f"Table {table_ref} pacing check")
    card["details"] = {
        "table_id": table_ref,
        "guest_name": result["table"].get("guest_name") if result["table"] else None,
        "current_course": result["table"].get("current_course") if result["table"] else None,
        "elapsed_minutes": result["elapsed_minutes"],
        "elapsed_source": result["elapsed_source"],
        "pacing_alert": result["pacing_alert"],
    }
    if result["pacing_alert"]:
        card["suggestions"] = [{
            "label": "Check with the kitchen and consider a small make-good",
            "detail": "Elapsed time is past the pacing threshold — a quick kitchen check-in, or a complimentary bite/refill while they wait, keeps the table happy.",
            "source": "local_fallback",
        }]
    return card


# ---------------------------------------------------------------------------
# Dish suggestion
# ---------------------------------------------------------------------------

def parse_course(text: str) -> str | None:
    if "dessert" in text:
        return "dessert"
    if "appetizer" in text or "starter" in text:
        return "appetizer"
    if "main" in text or "entree" in text or "entrée" in text:
        return "main"
    return None


def build_dish_suggestion_card(transcript: str, transcript_source: str) -> dict:
    text = transcript.lower()
    table_ref = parse_table_ref(text)
    tags = parse_tags(text)
    dietary = [t for t in tags if t in dish_suggestions.DIETARY_TAGS]
    mood = [t for t in tags if t in dish_suggestions.MOOD_TAGS]
    course = parse_course(text)

    matches = dish_suggestions.suggest_dishes(dietary_tags=dietary, mood_tags=mood, course=course, limit=3)
    severity = "info" if matches else "warning"
    title = "Dish suggestion" + (f" for table {table_ref}" if table_ref else "")
    card = _base_card("dish_suggestion", transcript, transcript_source, severity, title)
    card["details"] = {
        "table_id": table_ref,
        "requested_tags": sorted(tags),
        "matches": [{"id": d["id"], "name": d["name"], "course": d["course"]} for d in matches],
    }
    for d in matches:
        pairing = dish_suggestions.enrich_with_pairing(d["name"])
        card["suggestions"].append({"label": d["name"], "detail": pairing["suggestion"], "source": pairing["source"]})
    return card


def build_unclassified_card(transcript: str, transcript_source: str) -> dict:
    card = _base_card("unclassified", transcript, transcript_source, "info", "Couldn't classify this memo")
    card["details"] = {"note": "No shortage/seating/pacing/dish-suggestion signal recognized in this transcript."}
    return card


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------

def process_transcript(transcript: str, transcript_source: str) -> dict:
    intent = classify_intent(transcript.lower())
    builder = {
        "shortage": build_shortage_card,
        "seating": build_seating_card,
        "course_timing": build_course_timing_card,
        "dish_suggestion": build_dish_suggestion_card,
        "unclassified": build_unclassified_card,
    }[intent]
    return builder(transcript, transcript_source)


def process_voice_memo(audio_base64: str | None, text_fallback: str | None) -> dict:
    transcription = elevenlabs_client.transcribe(audio_base64, text_fallback)
    card = process_transcript(transcription["transcript"], transcription["source"])
    if transcription.get("note"):
        card["transcription_note"] = transcription["note"]
    return card
