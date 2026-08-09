"""
Tavily integration — real-time substitution research.

Real flow: query Tavily's Search API for a substitute for the missing
ingredient in the specific affected dish, with include_answer on so we get
a synthesized suggestion plus sources in one call.

Demo mode: if no TAVILY_API_KEY is set, or the call fails, fall back to a
small local substitution table so the alert still carries a suggestion.
"""
import requests

from app import config

SEARCH_URL = "https://api.tavily.com/search"

LOCAL_SUBSTITUTES = {
    "carrot": ["parsnip", "sweet potato", "butternut squash"],
    "salmon": ["arctic char", "trout"],
    "beef": ["lamb shoulder", "bison"],
    "duck breast": ["chicken thigh (skin-on)", "pork tenderloin"],
}


def find_substitute(ingredient: str, dish_name: str) -> dict:
    """Return {"suggestion": str, "sources": [str], "source": "tavily" | "local_fallback"}."""
    if config.TAVILY_API_KEY:
        try:
            query = f"best substitute for {ingredient} in {dish_name} recipe"
            resp = requests.post(
                SEARCH_URL,
                json={
                    "api_key": config.TAVILY_API_KEY,
                    "query": query,
                    "include_answer": "advanced",
                    "max_results": 3,
                },
                timeout=15,
            )
            resp.raise_for_status()
            payload = resp.json()
            answer = payload.get("answer")
            sources = [r.get("url") for r in payload.get("results", []) if r.get("url")]
            if answer:
                return {"suggestion": answer, "sources": sources, "source": "tavily"}
        except Exception as exc:  # noqa: BLE001
            return _local_fallback(ingredient, note=f"Tavily call failed: {exc}")

    return _local_fallback(ingredient)


def _local_fallback(ingredient: str, note: str | None = None) -> dict:
    options = LOCAL_SUBSTITUTES.get(ingredient.lower(), ["chef's discretion — no local match on file"])
    result = {
        "suggestion": f"Try: {', '.join(options)}.",
        "sources": [],
        "source": "local_fallback",
    }
    if note:
        result["note"] = note
    return result


def suggest_pairing(dish_name: str) -> dict:
    """Front-of-house dish-suggestion enrichment: a quick wine/drink pairing
    or upsell angle a server can mention when recommending `dish_name`."""
    if config.TAVILY_API_KEY:
        try:
            query = f"best simple wine or drink pairing for {dish_name} at a restaurant"
            resp = requests.post(
                SEARCH_URL,
                json={
                    "api_key": config.TAVILY_API_KEY,
                    "query": query,
                    "include_answer": "basic",
                    "max_results": 2,
                },
                timeout=15,
            )
            resp.raise_for_status()
            payload = resp.json()
            answer = payload.get("answer")
            sources = [r.get("url") for r in payload.get("results", []) if r.get("url")]
            if answer:
                return {"suggestion": answer, "sources": sources, "source": "tavily"}
        except Exception as exc:  # noqa: BLE001
            return _local_pairing_fallback(dish_name, note=f"Tavily call failed: {exc}")

    return _local_pairing_fallback(dish_name)


def _local_pairing_fallback(dish_name: str, note: str | None = None) -> dict:
    result = {
        "suggestion": f"Pair {dish_name} with a crisp house white or the seasonal mocktail — confirm dietary needs before suggesting dessert wine.",
        "sources": [],
        "source": "local_fallback",
    }
    if note:
        result["note"] = note
    return result
