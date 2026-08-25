# KitchenPulse

Voice-first operations copilot for a hotel restaurant — now a **multi-language monorepo**:

| Layer | Language | Role |
|-------|----------|------|
| **Engine** | Rust | Seating, pacing, 86-list, SQLite persistence, alert log |
| **Orchestrator** | Python | FastAPI, STT, optional LLM NLU, Tavily/Stay22/Slack |
| **Web console** | TypeScript | React dashboard, WebSocket live feed, floor map |
| **Native host app** | Swift | macOS menu bar + floor/alerts, notifications |

Every external integration still has a mock/fallback path — the whole pipeline runs with **zero API keys**.

## Quick start — terminal demo (no server)

```bash
pip install -r requirements.txt
python3 -m maturin build --release --manifest-path crates/engine-py/Cargo.toml --out /tmp/wheels
pip install /tmp/wheels/*.whl
PYTHONPATH=services/api KITCHENPULSE_DB=:memory: python demo/run_demo.py
```

## Full stack (API + web dashboard)

```bash
# Build Rust PyO3 extension + web UI
python3 -m maturin build --release --manifest-path crates/engine-py/Cargo.toml --out /tmp/wheels && pip install /tmp/wheels/*.whl
cd apps/web && npm install && npm run build && cd ../..

cp .env.example .env   # optional sponsor keys
PYTHONPATH=services/api uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** — React dashboard with live WebSocket updates and floor map.

## Rust engine CLI

```bash
cargo run -p kitchenpulse-engine -- replay --memos demo/memos.json
cargo run -p kitchenpulse-engine -- floor
```

## macOS native app

See [apps/macos/README.md](apps/macos/README.md). Requires macOS 14+ and Xcode/Swift 5.9.

```bash
cd apps/macos/KitchenPulse && swift build -c release
```

## API

- `POST /voice-memo` — `{"transcript": "...", "channels": ["dashboard"]}` (or `audio_base64`)
- `GET /alerts` — all alerts, newest first
- `GET /floor` — table occupancy + 86 list
- `POST /alerts/{id}/resolve` — `{"resolution": "..."}`
- `WS /ws` — snapshot + live alert/floor updates

## NLU modes

Set in `.env`:

- `KITCHENPULSE_NLU=keywords` (default) — Rust keyword classifier, zero keys
- `KITCHENPULSE_NLU=llm` — OpenAI-compatible JSON extractor, falls back to keywords if no key

## Project layout

```
kitchenpulse/
  schemas/              JSON Schema (Alert, Table, FloorState, Intent)
  fixtures/             menu.json, guests.json, tables.json
  crates/engine/        Rust core + SQLite + CLI
  crates/engine-py/     PyO3 bindings for Python
  services/api/         FastAPI orchestrator
  apps/web/             Vite + React dashboard
  apps/macos/           SwiftUI macOS app
  demo/                 Terminal demo + memo replay JSON
```

## Try these memos

- `we're down to our last two pounds of carrots` → warning, substitution suggestion
- `we are completely out of salmon, none left in the walk-in` → critical, Stay22 card
- `Table 9 has been waiting 25 minutes on their mains` → pacing alert
- `Table for 4, celebrating an anniversary` → patio seating suggestion
