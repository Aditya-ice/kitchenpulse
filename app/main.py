from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import alerts_store, processor

app = FastAPI(title="KitchenPulse")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DASHBOARD_INDEX = Path(__file__).resolve().parent.parent / "dashboard" / "index.html"


class VoiceMemoIn(BaseModel):
    transcript: Optional[str] = None  # kiosk text fallback / typed memo
    audio_base64: Optional[str] = None  # base64 wav/mp3 from the kiosk mic
    channels: list[str] = ["dashboard"]


class ResolveIn(BaseModel):
    resolution: Optional[str] = None


@app.get("/")
def dashboard():
    return FileResponse(DASHBOARD_INDEX)


@app.post("/voice-memo")
def voice_memo(payload: VoiceMemoIn):
    if not payload.transcript and not payload.audio_base64:
        raise HTTPException(400, "Provide transcript and/or audio_base64.")
    alert = processor.process_voice_memo(payload.audio_base64, payload.transcript)
    alerts_store.save(alert)
    dispatched = alerts_store.dispatch(alert, payload.channels)
    alert["dispatched"] = dispatched
    return alert


@app.get("/alerts")
def alerts():
    return alerts_store.list_alerts()


@app.post("/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: str, payload: ResolveIn):
    alert = alerts_store.resolve(alert_id, payload.resolution)
    if not alert:
        raise HTTPException(404, "Alert not found.")
    return alert


@app.get("/health")
def health():
    return {"status": "ok"}
