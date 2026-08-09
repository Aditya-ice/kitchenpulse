"""
ElevenLabs integration — voice capture for the kitchen kiosk.

Real flow: the kiosk records audio and POSTs it here for transcription via
ElevenLabs' speech-to-text endpoint. Verify the exact endpoint/model id
against the current docs (https://elevenlabs.io/docs) before the demo —
API surfaces move fast; as of this writing it's the Scribe model family
served from POST https://api.elevenlabs.io/v1/speech-to-text.

Demo mode: if no ELEVENLABS_API_KEY is set, or no audio is provided, the
kiosk UI's text field is used directly as the "transcript" so the whole
pipeline still runs end-to-end without a live key or a microphone.
"""
import base64
import io

import requests

from app import config

STT_URL = "https://api.elevenlabs.io/v1/speech-to-text"
STT_MODEL_ID = "scribe_v1"  # confirm current model id against docs before demo


def transcribe(audio_base64: str | None, text_fallback: str | None) -> dict:
    """Return {"transcript": str, "source": "elevenlabs" | "kiosk_text_fallback"}."""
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
        except Exception as exc:  # noqa: BLE001 - demo must never hard-fail here
            return {
                "transcript": text_fallback or "",
                "source": "kiosk_text_fallback",
                "note": f"ElevenLabs call failed, used kiosk text instead: {exc}",
            }

    return {"transcript": text_fallback or "", "source": "kiosk_text_fallback"}
