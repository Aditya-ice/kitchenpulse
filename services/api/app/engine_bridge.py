"""Repo paths and the Rust engine (PyO3, with CLI fallback)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.getenv("KITCHENPULSE_DATA_DIR", ROOT / "fixtures"))
DB_PATH = os.getenv("KITCHENPULSE_DB", str(ROOT / "var" / "kitchenpulse.db"))

_ENGINE = None
_LOCK = threading.Lock()


def _load_pyo3():
    try:
        from kitchenpulse_engine import Engine  # type: ignore

        return Engine(str(DATA_DIR), DB_PATH)
    except ImportError:
        return None


class _CliEngine:
    """Fallback when the PyO3 extension is not installed."""

    def __init__(self, data_dir: str, db_path: str):
        self.data_dir = data_dir
        self.db_path = db_path
        binary = shutil.which("kitchenpulse-engine")
        built = ROOT / "target" / "debug" / "kitchenpulse-engine"
        self.bin = binary or (str(built) if built.exists() else None)
        if not self.bin:
            raise RuntimeError(
                "kitchenpulse_engine PyO3 module not found and kitchenpulse-engine binary is missing. "
                "Run: maturin develop --manifest-path crates/engine-py/Cargo.toml"
            )

    def _run(self, *args: str) -> str:
        cmd = [self.bin, "--data", self.data_dir, "--db", self.db_path, *args]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr or proc.stdout)
        return proc.stdout

    def process_transcript(self, transcript: str, source: str) -> str:
        return self._run("process", "--transcript", transcript, "--source", source)

    def apply_intent(self, intent_json: str, transcript: str, source: str) -> str:
        # CLI has no apply-intent; keyword-process the transcript.
        _ = intent_json, source
        return self.process_transcript(transcript, source)

    def list_alerts(self) -> str:
        return self._run("alerts")

    def resolve_alert(self, alert_id: str, resolution: str | None) -> str | None:
        _ = alert_id, resolution
        return None

    def floor_state(self) -> str:
        return self._run("floor")


def get_engine():
    global _ENGINE
    with _LOCK:
        if _ENGINE is None:
            _ENGINE = _load_pyo3() or _CliEngine(str(DATA_DIR), DB_PATH)
        return _ENGINE


def reset_engine_for_demo(memory: bool = True):
    """Tests/demo: in-memory DB so each run starts from seed data."""
    global _ENGINE, DB_PATH
    with _LOCK:
        if memory:
            os.environ["KITCHENPULSE_DB"] = ":memory:"
            DB_PATH = ":memory:"
        _ENGINE = _load_pyo3()
        if _ENGINE is None:
            _ENGINE = _CliEngine(str(DATA_DIR), DB_PATH)
        return _ENGINE


def engine_process(transcript: str, source: str) -> dict:
    return json.loads(get_engine().process_transcript(transcript, source))


def engine_apply_intent(intent: dict, transcript: str, source: str) -> dict:
    raw = json.dumps(intent)
    fn = getattr(get_engine(), "apply_intent", None)
    if fn is None:
        return engine_process(transcript, source)
    return json.loads(fn(raw, transcript, source))


def engine_list_alerts() -> list:
    return json.loads(get_engine().list_alerts())


def engine_resolve(alert_id: str, resolution: str | None) -> dict | None:
    raw = get_engine().resolve_alert(alert_id, resolution)
    return json.loads(raw) if raw else None


def engine_floor() -> dict:
    return json.loads(get_engine().floor_state())
