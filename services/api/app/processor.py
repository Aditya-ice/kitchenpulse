"""Orchestration: STT + optional LLM NLU, then Rust engine, then sponsor APIs."""
from app import engine_bridge
from app.integrations import elevenlabs_client, stay22_client, tavily_client
from app.nlu import extract_intent


def _enrich(card: dict) -> dict:
    details = card.get("details") or {}
    if card.get("type") == "shortage":
        ingredient = details.get("ingredient")
        dishes = details.get("affected_dishes") or []
        if ingredient and dishes:
            sub = tavily_client.find_substitute(ingredient, dishes[0]["name"])
            card["suggestions"] = [{"label": sub["suggestion"], "source": sub["source"]}]
            if sub.get("note"):
                card["suggestions"][0]["detail"] = sub["note"]
        if card.get("nearby_options"):
            live = stay22_client.nearby_options()
            if live.get("source") == "stay22":
                card["nearby_options"] = live
    elif card.get("type") == "dish_suggestion":
        enriched = []
        for s in card.get("suggestions") or []:
            pairing = tavily_client.suggest_pairing(s.get("label") or "")
            if pairing.get("source") == "tavily":
                enriched.append({"label": s.get("label"), "detail": pairing["suggestion"], "source": "tavily"})
            else:
                enriched.append(s)
        card["suggestions"] = enriched
    elif card.get("type") == "seating" and card.get("nearby_options"):
        live = stay22_client.nearby_options()
        if live.get("source") == "stay22":
            card["nearby_options"] = live
    return card


def process_transcript(transcript: str, transcript_source: str) -> dict:
    intent = extract_intent(transcript)
    if intent:
        card = engine_bridge.engine_apply_intent(intent, transcript, transcript_source)
    else:
        card = engine_bridge.engine_process(transcript, transcript_source)
    return _enrich(card)


def process_voice_memo(audio_base64: str | None, text_fallback: str | None) -> dict:
    transcription = elevenlabs_client.transcribe(audio_base64, text_fallback)
    card = process_transcript(transcription["transcript"], transcription["source"])
    if transcription.get("note"):
        card["transcription_note"] = transcription["note"]
    return card
