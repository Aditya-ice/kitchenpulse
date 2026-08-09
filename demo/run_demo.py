"""
Runs a handful of sample front-of-house / back-of-house memos straight
through the KitchenPulse pipeline and prints the resulting cards — no
server, no API keys, and no microphone required.

Usage: python demo/run_demo.py   (run from the kitchenpulse/ directory)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import processor  # noqa: E402

SAMPLE_MEMOS = [
    ("seating", "Table for 4, no dietary restrictions, celebrating an anniversary."),
    ("dish_suggestion", "Table 5 wants something light and gluten free."),
    ("course_timing", "Table 9 has been waiting 25 minutes on their mains."),
    ("course_timing", "Table 9 mains just came out."),
    ("shortage", "We are completely out of salmon, none left in the walk-in."),
    ("dish_suggestion", "What should we recommend at table 5 for dessert, something rich?"),
]


def describe(card: dict) -> None:
    print(f"\n[{card['type']}] {card['title']}  (severity: {card['severity']})")
    print(f"  transcript: \"{card['transcript']}\"")
    d = card["details"]
    if card["type"] == "seating":
        if d["assigned_table"]:
            print(f"  -> seated at {d['assigned_table']['table_id']} ({d['assigned_table']['section']}, cap {d['assigned_table']['capacity']})")
        else:
            print("  -> no table available")
    elif card["type"] == "dish_suggestion":
        for m in d["matches"]:
            print(f"  -> match: {m['name']} ({m['course']})")
    elif card["type"] == "course_timing":
        print(f"  -> table {d.get('table_id')}: current course {d.get('current_course')}, elapsed {d.get('elapsed_minutes')} min, pacing_alert={d.get('pacing_alert')}")
    elif card["type"] == "shortage":
        if d["affected_dishes"]:
            print(f"  -> affected dishes: {', '.join(x['name'] for x in d['affected_dishes'])}")
        for g in d["affected_guests"]:
            vip = " (VIP)" if g["vip"] else ""
            print(f"     - {g['guest_name']}{vip}, table {g['table']}, {g['affected_portions']} portion(s)")
    for s in card["suggestions"]:
        print(f"  -> suggestion ({s['source']}): {s['label']}" + (f" — {s['detail']}" if s.get("detail") else ""))
    if card["nearby_options"]:
        print(f"  -> guest fallback triggered ({card['nearby_options']['source']}):")
        for opt in card["nearby_options"]["options"]:
            print(f"     - {opt['name']} ({opt['distance']}): {opt['note']}")


def main():
    print("=" * 78)
    print("KitchenPulse demo — front-of-house + back-of-house voice memos")
    print("=" * 78)
    last_card = None
    for expected_type, memo in SAMPLE_MEMOS:
        card = processor.process_transcript(memo, "kiosk_text_fallback")
        assert card["type"] == expected_type, f"expected {expected_type}, classified as {card['type']}"
        describe(card)
        last_card = card
    print("\nFull JSON of the last card:\n")
    print(json.dumps(last_card, indent=2))


if __name__ == "__main__":
    main()
