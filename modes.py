"""Game modes and deterministic daily-challenge helpers."""

from __future__ import annotations

import hashlib
from datetime import date

MODES = ("standard", "daily", "classic")
MODE_LABELS = {
    "standard": "STANDARD",
    "daily": "DAILY",
    "classic": "CLASSIC",
}
MODE_DESCRIPTIONS = {
    "standard": "wave scripts, bosses, modules and mutators",
    "daily": "fixed-seed standard run; one board per date",
    "classic": "formation, UFO and divers only",
}
DAILY_BOARD_DAYS = 60


def today_key() -> str:
    """Local-calendar date key used by the daily board."""
    return date.today().isoformat()


def daily_seed(key: str) -> int:
    """Stable seed from a YYYY-MM-DD key, independent of Python's hash seed."""
    digest = hashlib.sha256(f"space-invaders-daily:{key}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def mode_label(mode: str) -> str:
    return MODE_LABELS.get(mode, MODE_LABELS["standard"])
