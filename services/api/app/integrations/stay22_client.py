"""Stay22 nearby-options lookup with a static fallback list."""
import requests

from app import config

ACCOMMODATIONS_URL = "https://api.stay22.com/v2/accommodations"

STATIC_FALLBACK_OPTIONS = [
    {"name": "The Marlowe Rooftop Bar (in-hotel)", "distance": "same building", "note": "Can seat overflow guests for drinks + a light bites menu while the kitchen catches up."},
    {"name": "Fig & Salt Bistro", "distance": "0.2 mi", "note": "Partner venue, similar price point, can take walk-ins."},
    {"name": "Riverside Grill", "distance": "0.4 mi", "note": "Good fallback for larger groups (8+)."},
]


def nearby_options(location: str | None = None, checkin: str | None = None, checkout: str | None = None) -> dict:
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
    partner_id = config.STAY22_PARTNER_ID or "YOUR_PARTNER_ID"
    return f"https://www.stay22.com/embed/gm?partner_id={partner_id}&location={location}&checkin={date}"
