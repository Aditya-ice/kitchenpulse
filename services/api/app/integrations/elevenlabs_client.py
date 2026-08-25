"""ElevenLabs STT with kiosk text fallback."""
import base64
import io

import requests

from app import config

STT_URL = "https://api.elevenlabs.io/v1/speech-to-text"
STT_MODEL_ID = "scribe_v1"


def transcribe(audio_base64: str | None, text_fallback: str | None) -> dict:
    if audio_base64 and config.ELEVENLABS_API_KEY:
        try:
            audio_bytes = base64.b64decode(audio_base64)
            files = {"file": ("memo.wav", io.BytesIO(audio_bytes), "audio/wav")}
            data = {"model_id": STT_MODEL_ID}
            headers = {"xi-api-key": config.ELEVENLABS_API_KEY}
            resp = requests.post(STT_URL, headers=headers, files=files, data=data, timeout=20)
            resp.raise_for_status()
            payload = resp.json()
            transcript = payload.get("text") or payload.get("transcript") or ""
            if transcript:
                return {"transcript": transcript, "source": "elevenlabs"}
        except Exception as exc:  # noqa: BLE001
            return {
                "transcript": text_fallback or "",
                "source": "kiosk_text_fallback",
                "note": f"ElevenLabs call failed, used kiosk text instead: {exc}",
            }

    return {"transcript": text_fallback or "", "source": "kiosk_text_fallback"}
