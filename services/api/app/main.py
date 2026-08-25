from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import alerts_store, engine_bridge, processor

app = FastAPI(title="KitchenPulse", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT = Path(__file__).resolve().parents[3]
WEB_DIST = ROOT / "apps" / "web" / "dist"
WEB_INDEX = WEB_DIST / "index.html"
LEGACY_DASHBOARD = ROOT / "dashboard" / "index.html"


class VoiceMemoIn(BaseModel):
    transcript: Optional[str] = None
    audio_base64: Optional[str] = None
    channels: list[str] = ["dashboard"]


class ResolveIn(BaseModel):
    resolution: Optional[str] = None


class Hub:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, payload: dict) -> None:
        dead = []
        data = json.dumps(payload)
        for ws in list(self.clients):
            try:
                await ws.send_text(data)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


hub = Hub()


async def _notify(alert: dict) -> None:
    await hub.broadcast({"type": "alert", "alert": alert, "floor": engine_bridge.engine_floor()})


@app.post("/voice-memo")
async def voice_memo(payload: VoiceMemoIn):
    if not payload.transcript and not payload.audio_base64:
        raise HTTPException(400, "Provide transcript and/or audio_base64.")
    alert = processor.process_voice_memo(payload.audio_base64, payload.transcript)
    dispatched = alerts_store.dispatch(alert, payload.channels)
    alert["dispatched"] = dispatched
    await _notify(alert)
    return alert


@app.get("/alerts")
def alerts():
    return engine_bridge.engine_list_alerts()


@app.post("/alerts/{alert_id}/resolve")
async def resolve_alert(alert_id: str, payload: ResolveIn):
    alert = engine_bridge.engine_resolve(alert_id, payload.resolution)
    if not alert:
        raise HTTPException(404, "Alert not found.")
    await hub.broadcast({"type": "resolved", "alert": alert, "floor": engine_bridge.engine_floor()})
    return alert


@app.get("/floor")
def floor():
    return engine_bridge.engine_floor()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await hub.connect(ws)
    try:
        await ws.send_text(json.dumps({
            "type": "snapshot",
            "alerts": engine_bridge.engine_list_alerts(),
            "floor": engine_bridge.engine_floor(),
        }))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)


@app.get("/")
def dashboard():
    if WEB_INDEX.exists():
        return FileResponse(WEB_INDEX)
    if LEGACY_DASHBOARD.exists():
        return FileResponse(LEGACY_DASHBOARD)
    return {"service": "kitchenpulse", "docs": "/docs"}


if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")
