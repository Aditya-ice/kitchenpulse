"""
Stay22 integration — guest fallback / nearby options.

Important: Stay22's actual product is accommodation & venue search (a map
aggregating Booking.com, VRBO, Expedia, Hotels.com), not a hotel's internal
reservation system. It has no idea who is booked into this specific
restaurant tonight — that comes from the mocked PMS in app/data/guests.json.
What Stay22 IS genuinely useful for here: when a disruption is bad enough
that guests may need to be redirected elsewhere, hand the manager a
ready-made "here's what's nearby" card.

Real flow: Stay22's Accommodations API has a demo mode with no key needed
(rate-limited to 5 req/min) per https://dev.stay22.com/docs/api. The
embeddable map widget needs partner_id + location + date. Confirm the exact
demo endpoint against current docs before the live demo — fill in
STAY22_API_KEY / STAY22_PARTNER_ID in .env once you have real values.

Demo mode: if the call isn't configured or fails, return a small static
list of nearby options so the "guest fallback" card never comes up empty.
"""
import requests

from app import config

# Placeholder per Stay22 dev docs (https://dev.stay22.com/docs/api) — confirm
# path/params against current docs before relying on this in a live demo.
ACCOMMODATIONS_URL = "https://api.stay22.com/v2/accommodations"

STATIC_FALLBACK_OPTIONS = [
    {"name": "The Marlowe Rooftop Bar (in-hotel)", "distance": "same building", "note": "Can seat overflow guests for drinks + a light bites menu while the kitchen catches up."},
    {"name": "Fig & Salt Bistro", "distance": "0.2 mi", "note": "Partner venue, similar price point, can take walk-ins."},
    {"name": "Riverside Grill", "distance": "0.4 mi", "note": "Good fallback for larger groups (8+)."},
]


def nearby_options(location: str | None = None, checkin: str | None = None, checkout: str | None = None) -> dict:
    """Return {"options": [...], "source": "stay22" | "static_fallback"}."""
    if config.STAY22_API_KEY and config.STAY22_PARTNER_ID:
        try:
            params = {
                "partner_id": config.STAY22_PARTNER_ID,
                "lat": config.RESTAURANT_LAT,
                "lng": config.RESTAURANT_LNG,
                "checkin": checkin,
                "checkout": checkout,
            }
            headers = {"Authorization": f"Bearer {config.STAY22_API_KEY}"}
            resp = requests.get(ACCOMMODATIONS_URL, params=params, headers=headers, timeout=15)
            resp.raise_for_status()
            payload = resp.json()
            options = payload.get("results", [])
            if options:
                return {"options": options, "source": "stay22"}
        except Exception as exc:  # noqa: BLE001
            return {"options": STATIC_FALLBACK_OPTIONS, "source": "static_fallback", "note": f"Stay22 call failed: {exc}"}

    return {"options": STATIC_FALLBACK_OPTIONS, "source": "static_fallback"}


def map_widget_url(location: str, date: str) -> str:
    """Build the embeddable Stay22 map widget URL (needs partner_id + location + date)."""
    partner_id = config.STAY22_PARTNER_ID or "YOUR_PARTNER_ID"
    return f"https://www.stay22.com/embed/gm?partner_id={partner_id}&location={location}&checkin={date}"
