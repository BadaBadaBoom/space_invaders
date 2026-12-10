"""Persistent local profile, achievements and cosmetic palette unlocks."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from config import SHIP_PALETTES
from modes import today_key

PROFILE_FILE = Path(os.environ.get(
    "SPACE_INVADERS_PROFILE",
    Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    / "space_invaders" / "profile.json",
)).expanduser()

DEFAULT_PROFILE = {
    "runs": 0,
    "best_score": 0,
    "best_wave": 0,
    "bosses_killed": 0,
    "modules_destroyed": 0,
    "gold_medals": 0,
    "silver_medals": 0,
    "bronze_medals": 0,
    "s_ranks": 0,
    "daily_runs": 0,
    "daily_claimed": "",
    "daily_last": "",
    "daily_streak": 0,
    "classic_runs": 0,
    "unlocked_palettes": ["classic"],
    "achievements": [],
}

# Palette id -> (label, condition description, predicate).
PALETTE_UNLOCKS = {
    "classic": ("CLASSIC", "available from the start", lambda p: True),
    "ice": ("ICE", "earn 5 gold wave medals", lambda p: p["gold_medals"] >= 5),
    "solar": ("SOLAR", "earn an S run grade", lambda p: p["s_ranks"] >= 1),
    "violet": ("VIOLET", "destroy 3 capital ships",
               lambda p: p["bosses_killed"] >= 3),
}

# id, label, description, predicate.
ACHIEVEMENTS = (
    ("first_run", "FIRST RUN", "finish a run", lambda p: p["runs"] >= 1),
    ("wave10", "TEN WAVES", "reach wave 10", lambda p: p["best_wave"] >= 10),
    ("wave20", "TWENTY WAVES", "reach wave 20", lambda p: p["best_wave"] >= 20),
    ("boss1", "FIRST CAPITAL", "destroy a capital ship",
     lambda p: p["bosses_killed"] >= 1),
    ("boss5", "FLEET BREAKER", "destroy 5 capital ships",
     lambda p: p["bosses_killed"] >= 5),
    ("module10", "WEAK POINTS", "destroy 10 boss modules",
     lambda p: p["modules_destroyed"] >= 10),
    ("gold1", "GOLD STANDARD", "earn a gold wave medal",
     lambda p: p["gold_medals"] >= 1),
    ("srank", "S RANK", "finish a run with an S grade",
     lambda p: p["s_ranks"] >= 1),
    ("daily1", "DAILY RUN", "finish a Daily run",
     lambda p: p["daily_runs"] >= 1),
    ("classic1", "PURIST", "finish a Classic run",
     lambda p: p["classic_runs"] >= 1),
)


def _int(value: object, fallback: int = 0) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return fallback


def load_profile(path: Path | None = None) -> dict:
    """Load the local profile, validating each field independently."""
    file = Path(path) if path is not None else PROFILE_FILE
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    out = dict(DEFAULT_PROFILE)
    for key in ("runs", "best_score", "best_wave", "bosses_killed",
                "modules_destroyed", "gold_medals", "silver_medals",
                "bronze_medals", "s_ranks", "daily_runs", "daily_streak",
                "classic_runs"):
        out[key] = _int(raw.get(key), out[key])
    for key in ("daily_claimed", "daily_last"):
        value = raw.get(key)
        out[key] = value if isinstance(value, str) else ""
    palettes = raw.get("unlocked_palettes")
    unlocked = ["classic"]
    if isinstance(palettes, list):
        for palette in palettes:
            if isinstance(palette, str) and palette in SHIP_PALETTES:
                if palette not in unlocked:
                    unlocked.append(palette)
    out["unlocked_palettes"] = unlocked
    achievements = raw.get("achievements")
    if isinstance(achievements, list):
        valid = {item[0] for item in ACHIEVEMENTS}
        out["achievements"] = [str(item) for item in achievements
                               if str(item) in valid]
    return out


def save_profile(profile: dict, path: Path | None = None) -> None:
    """Write the profile atomically; a read-only home directory is harmless."""
    file = Path(path) if path is not None else PROFILE_FILE
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        temp = file.with_name(file.name + ".tmp")
        temp.write_text(json.dumps(profile, indent=2) + "\n",
                        encoding="utf-8")
        os.replace(temp, file)
    except OSError:
        pass


def record_run(profile: dict, game,
               day_key: str | None = None) -> tuple[list[str], list[str]]:
    """Fold a scored run into the profile; return new palettes/achievements."""
    if (getattr(game, "mode", "standard") == "daily"
            and not getattr(game, "daily_available", True)):
        return [], []
    profile["runs"] = _int(profile.get("runs")) + 1
    profile["best_score"] = max(_int(profile.get("best_score")), game.score)
    profile["best_wave"] = max(_int(profile.get("best_wave")), game.wave)
    profile["bosses_killed"] = (_int(profile.get("bosses_killed"))
                                + int(getattr(game, "bosses_killed", 0)))
    profile["modules_destroyed"] = (
        _int(profile.get("modules_destroyed"))
        + int(getattr(game, "modules_destroyed", 0)))
    profile["gold_medals"] = (_int(profile.get("gold_medals"))
                              + int(getattr(game, "gold_medals", 0)))
    profile["silver_medals"] = (_int(profile.get("silver_medals"))
                                + int(getattr(game, "silver_medals", 0)))
    profile["bronze_medals"] = (_int(profile.get("bronze_medals"))
                                + int(getattr(game, "bronze_medals", 0)))
    mode = getattr(game, "mode", "standard")
    if mode == "daily":
        daily_key = (day_key or getattr(game, "daily_key", None)
                     or today_key())
        profile["daily_runs"] = _int(profile.get("daily_runs")) + 1
        if profile.get("daily_claimed") != daily_key:
            last = str(profile.get("daily_last", ""))
            streak = _int(profile.get("daily_streak"))
            consecutive = False
            try:
                if last:
                    consecutive = (
                        date.fromisoformat(daily_key)
                        - date.fromisoformat(last)
                    ).days == 1
            except ValueError:
                consecutive = False
            profile["daily_streak"] = streak + 1 if consecutive else 1
            profile["daily_claimed"] = daily_key
            profile["daily_last"] = daily_key
    elif mode == "classic":
        profile["classic_runs"] = _int(profile.get("classic_runs")) + 1
    if game.run_grade() == "S":
        profile["s_ranks"] = _int(profile.get("s_ranks")) + 1

    unlocked = set(profile.get("unlocked_palettes", ["classic"]))
    new_palettes = []
    for palette, (_label, _desc, predicate) in PALETTE_UNLOCKS.items():
        if palette not in unlocked and predicate(profile):
            unlocked.add(palette)
            new_palettes.append(palette)
    profile["unlocked_palettes"] = [p for p in SHIP_PALETTES if p in unlocked]

    earned = set(profile.get("achievements", []))
    new_achievements = []
    for achievement_id, _label, _description, predicate in ACHIEVEMENTS:
        if achievement_id not in earned and predicate(profile):
            earned.add(achievement_id)
            new_achievements.append(achievement_id)
    profile["achievements"] = [item[0] for item in ACHIEVEMENTS
                               if item[0] in earned]
    return new_palettes, new_achievements
