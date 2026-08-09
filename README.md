# KitchenPulse

Voice-first operations copilot for a hotel restaurant. Full design rationale is in `KitchenPulse_Architecture.docx` (in the outputs folder, one level up). This is the working prototype scaffold.

## What it does

A staff member speaks (or types, in demo mode) a memo like "we're running low on carrots." The system:

1. Transcribes it (ElevenLabs, with a text-fallback so the demo never depends on a live mic/key).
2. Extracts the ingredient + severity.
3. Looks up every affected dish (mock menu/recipe data) and every affected guest reservation (mock hotel PMS data).
4. Gets a real-time substitution suggestion (Tavily).
5. If the disruption is big enough (VIP affected, or 6+ portions), pulls a "nearby options" card for the guests (Stay22).
6. Saves the alert to the live dashboard, and optionally mirrors it to Slack/email/SMS.

Every external integration has a working mock/fallback path, so the whole pipeline runs with **zero API keys**. Drop real keys into `.env` (copy from `.env.example`) to switch each piece over to the live sponsor API.

## Quick start — no server, no keys

```bash
cd kitchenpulse
pip install -r requirements.txt --break-system-packages   # or use a venv
python demo/run_demo.py
```

This runs three sample memos straight through the pipeline and prints the resulting alerts to the terminal.

## Full app (dashboard + API)

```bash
cd kitchenpulse
cp .env.example .env        # fill in whatever sponsor keys you've redeemed
pip install -r requirements.txt --break-system-packages
uvicorn app.main:app --reload --port 8000
```

Then open `http://localhost:8000` — that's the live dashboard. Type a memo in the composer box, tick any extra alert channels, hit "Send memo," and watch the alert card appear (and Tavily/Stay22 sections populate if a severe/high-impact memo is sent).

### API

- `POST /voice-memo` — `{"transcript": "...", "channels": ["dashboard","slack"]}` (or `audio_base64` instead of/with `transcript`)
- `GET /alerts` — all alerts, newest first
- `POST /alerts/{id}/resolve` — `{"resolution": "..."}`

## Try these memos in the dashboard

- `we're down to our last two pounds of carrots` → warning, affects the tasting menu + carrot salad + bourguignon, substitution suggestion appears.
- `we are completely out of salmon, none left in the walk-in` → critical, escalates because 4 salmon portions are booked for one table, Stay22 nearby-options card appears.
- `just a heads up, we're getting low on lemons but it's not urgent` → lemon isn't in the tracked ingredient list yet (see `app/data/menu.json` to extend it) — a good example of the extraction returning nothing and the system staying quiet rather than guessing.

## Project layout

```
kitchenpulse/
  app/
    main.py                  FastAPI app: /voice-memo, /alerts, /alerts/{id}/resolve
    processor.py              extraction + dish/guest cross-reference + alert assembly
    alerts_store.py           in-memory store + Slack/email/SMS dispatch
    config.py                 env var loading, escalation thresholds
    integrations/
      elevenlabs_client.py    transcription (+ text fallback)
      tavily_client.py        substitution search (+ local fallback table)
      stay22_client.py        nearby-options lookup (+ static fallback)
    data/
      menu.json               mock recipe graph (dish -> ingredients)
      guests.json              mock hotel PMS (reservations -> pre-ordered dishes, VIP flag)
  dashboard/
    index.html                live ops dashboard (polls /alerts every 4s)
  demo/
    run_demo.py                terminal-only pipeline test, no server needed
```

## Known gaps (see architecture doc §7 for the full "real vs. mocked" list)

- `app/data/menu.json` and `guests.json` are hand-written sample data, not a real POS/PMS feed.
- Extraction is keyword-based, not an LLM — reliable for the demo, but only recognizes ingredients already listed in `menu.json`.
- Stay22 and ElevenLabs endpoint paths/model ids are best-effort based on public docs as of this writing — re-check against current docs before a live demo with real keys.
