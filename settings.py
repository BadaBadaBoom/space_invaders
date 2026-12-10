"""Persistent user settings and accessibility options."""

from __future__ import annotations

import json
import os
from pathlib import Path

from config import SHIP_PALETTES

SETTINGS_FILE = Path(os.environ.get(
    "SPACE_INVADERS_SETTINGS",
    Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    / "space_invaders" / "settings.json",
)).expanduser()

DEFAULT_SETTINGS = {
    "music_volume": 0.32,
    "music_muted": False,
    "crt_preset": "medium",
    "crt_intensity": 1.0,
    "shake": 1.0,
    "flashes": True,
    "colorblind": False,
    "palette": "classic",
}
CRT_PRESETS = ("off", "low", "medium", "high")
SHAKE_STEPS = (0.0, 0.25, 0.5, 0.75, 1.0)
SETTINGS_ITEMS = (
    "shake",
    "flashes",
    "colorblind",
    "palette",
    "crt_preset",
    "crt_intensity",
    "back",
)
SETTINGS_LABELS = {
    "shake": "SCREEN SHAKE",
    "flashes": "FLASH EFFECTS",
    "colorblind": "COLORBLIND BULLETS",
    "palette": "SHIP PALETTE",
    "crt_preset": "CRT FILTER",
    "crt_intensity": "CRT INTENSITY",
    "back": "BACK",
}


def _bool(value: object, fallback: bool) -> bool:
    return bool(value) if isinstance(value, bool) else fallback


def _clamp(value: object, low: float, high: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number))


def load_settings(path: Path | None = None) -> dict:
    """Load and validate settings, falling back to defaults per field."""
    file = Path(path) if path is not None else SETTINGS_FILE
    raw: object = {}
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    out = dict(DEFAULT_SETTINGS)
    out["music_volume"] = _clamp(raw.get("music_volume"),
                                 0.0, 1.0, out["music_volume"])
    out["music_muted"] = _bool(raw.get("music_muted"), out["music_muted"])
    preset = str(raw.get("crt_preset", out["crt_preset"])).lower()
    out["crt_preset"] = preset if preset in CRT_PRESETS else out["crt_preset"]
    out["crt_intensity"] = _clamp(raw.get("crt_intensity"),
                                  0.0, 1.0, out["crt_intensity"])
    out["shake"] = _clamp(raw.get("shake"), 0.0, 1.0, out["shake"])
    out["flashes"] = _bool(raw.get("flashes"), out["flashes"])
    out["colorblind"] = _bool(raw.get("colorblind"), out["colorblind"])
    palette = str(raw.get("palette", out["palette"]))
    out["palette"] = (palette if palette in SHIP_PALETTES
                      else out["palette"])
    return out


def save_settings(settings: dict, path: Path | None = None) -> None:
    """Write settings atomically; a read-only home directory is harmless."""
    file = Path(path) if path is not None else SETTINGS_FILE
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        temp = file.with_name(file.name + ".tmp")
        temp.write_text(json.dumps(settings, indent=2) + "\n",
                        encoding="utf-8")
        os.replace(temp, file)
    except OSError:
        pass
