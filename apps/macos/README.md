# KitchenPulse macOS app

Native SwiftUI host/kitchen surface for macOS 14+.

## Features

- Menu bar extra with last alert + quick memo composer
- Main window: floor map + live alert stack
- WebSocket feed from the local Python API (`/ws`)
- UserNotifications for **critical** shortage / pacing alerts
- Talks to `http://127.0.0.1:8000` by default (same API as the web dashboard)

## Build (on macOS)

```bash
cd apps/macos/KitchenPulse
swift build -c release
.build/release/KitchenPulse
```

Or open `Package.swift` in Xcode and run the **KitchenPulse** scheme.

## Prerequisites

Start the API from the repo root:

```bash
PYTHONPATH=services/api uvicorn app.main:app --reload --port 8000
```

## Future: embedded Rust engine (UniFFI)

The Rust core in `crates/engine` can be exposed to Swift via UniFFI so seating/86 still work when the Python API is down. The current macOS app uses HTTP + WebSocket; enable the `ffi` feature on the Rust crate and generate Swift bindings when you need offline host-stand mode.
