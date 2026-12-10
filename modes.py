"""Game modes and the shared daily score-board helpers."""

from __future__ import annotations

from datetime import date

# Only two playable modes. The Daily board is a view of today's runs from
# both modes, not a mode of its own.
MODES = ("standard", "classic")
MODE_LABELS = {
    "standard": "STANDARD",
    "classic": "CLASSIC",
}
MODE_DESCRIPTIONS = {
    "standard": "wave scripts, bosses, modules and mutators",
    "classic": "original arcade formation, bunkers and cannon",
}
SCORE_BOARDS = ("standard", "daily", "classic")
DAILY_BOARD_DAYS = 60


def today_key() -> str:
    """Local-calendar date key used by the daily board."""
    return date.today().isoformat()


def mode_label(mode: str) -> str:
    return MODE_LABELS.get(mode, MODE_LABELS["standard"])
