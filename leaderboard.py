"""Persistent top-100 high-score boards, split by game mode."""

from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path

from config import LEADERBOARD_SIZE, SCORES_FILE, clamp
from modes import DAILY_BOARD_DAYS, MODES, today_key


# One-word handles for the board. A finished run is stamped with one when it
# is saved, and it stays with the score across restarts.
SILLY_NAMES = (
    "BONK", "ZORP", "SPLAT", "GRONK", "BLORP", "FIZZLE", "WOBBLE", "PLONK",
    "TOAST", "TATER", "PICKLE", "WALRUS", "SPUD", "NUGGET", "BISCUIT",
    "GOOSE", "WOMBAT", "ZIGGY", "DOOFUS", "SQUID", "TOFU", "BEANS",
    "CABBAGE", "TURNIP", "CRUMPET", "BANJO", "KAZOO", "GRAVY", "MASH",
    "CHEESE", "COOKIE", "WAFFLE", "DONUT", "BAGEL", "PANCAKE", "PUDDING",
    "JELLY", "GOBLIN", "GNOME", "TROLL", "OGRE", "YETI", "MOTHMAN",
    "NESSIE", "BIGFOOT", "ROBOT", "TOASTER", "BLENDER", "KETTLE", "SPOON",
    "LADLE", "TEAPOT", "PLUNGER", "DUSTY", "SPLODGE", "WHISK", "BURRITO",
    "TACO", "NACHO", "SALSA", "GUAC", "PESTO", "HUMMUS", "KETCHUP",
    "MUSTARD", "OLIVE", "CELERY", "RADISH", "PUMPKIN", "SQUASH", "GOURD",
    "CUSTARD", "TRIFLE", "SCONE", "MUFFIN", "BAGPIPE", "TROMBONE", "TUBER",
    "SPROUT", "GARLIC", "ONION", "LEEK", "BASIL", "MINT", "THYME", "SAGE",
    "DILL", "FENNEL", "CUMIN", "NUTMEG", "CLOVE", "GINGER", "WASABI",
    "JALAPENO", "GHOST", "ZOMBIE", "VAMPIRE", "WEREWOLF", "MUMMY",
    "SKELETON", "PIRATE", "NINJA", "COWBOY", "WIZARD", "DWARF", "ELF",
    "FAIRY", "MERMAID", "KRAKEN", "CYCLOPS", "MINOTAUR", "GRIFFIN",
    "DRAGON", "PHOENIX", "UNICORN", "PEGASUS", "CENTAUR", "GOLEM", "IMP",
    "SPRITE", "BANSHEE", "KOBOLD", "MOOSE", "LLAMA", "ALPACA", "PENGUIN",
    "OTTER", "BADGER", "FERRET", "HAMSTER", "GOPHER", "BEAVER", "HADDOCK",
)

_NAME_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -'")


def clean_name(raw: object) -> str:
    """Uppercase, single-line handle of at most 12 characters."""
    if not isinstance(raw, str):
        return ""
    name = "".join(ch for ch in raw.upper() if ch in _NAME_CHARS)
    return " ".join(name.split())[:12].strip()


def random_name(taken: set[str] | frozenset[str] = frozenset()) -> str:
    """Pick a handle that is not already on the board, if one is left."""
    pool = [name for name in SILLY_NAMES if name not in taken]
    return random.choice(pool or list(SILLY_NAMES))


def _score_order(entry: dict[str, float | str]) -> tuple:
    return (-float(entry["score"]), -float(entry["wave"]),
            -float(entry["accuracy"]), -float(entry["avatars"]))


def _empty_boards() -> dict:
    return {"standard": [], "classic": [], "daily": {}}


class Leaderboard:
    """Persistent top-100 boards for Standard, Classic and Daily runs."""

    def __init__(self, path: Path | None = None, board: str = "standard",
                 daily_key: str | None = None) -> None:
        self.path = Path(path) if path is not None else SCORES_FILE
        self.data = self.load_data()
        self.board = "standard"
        self.daily_key: str | None = None
        self.entries: list[dict[str, float | str]] = []
        self.set_board(board, daily_key)

    # -- serialisation ----------------------------------------------------- #

    @staticmethod
    def _clean_list(raw: object) -> list[dict[str, float | str]]:
        if not isinstance(raw, list):
            return []
        entries = [Leaderboard.clean_entry(item) for item in raw]
        entries = [entry for entry in entries if entry is not None]
        entries.sort(key=_score_order)
        return entries[:LEADERBOARD_SIZE]

    def load_data(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if isinstance(raw, dict) and "boards" in raw:
            boards = raw.get("boards", {})
        elif isinstance(raw, dict):
            boards = {"standard": raw.get("scores", [])}
        elif isinstance(raw, list):
            boards = {"standard": raw}
        else:
            boards = {}
        if not isinstance(boards, dict):
            boards = {}
        out = _empty_boards()
        out["standard"] = self._clean_list(boards.get("standard", []))
        out["classic"] = self._clean_list(boards.get("classic", []))
        daily_raw = boards.get("daily", {})
        if isinstance(daily_raw, dict):
            keys = sorted(str(key) for key in daily_raw
                          if isinstance(key, str))[-DAILY_BOARD_DAYS:]
            for key in keys:
                cleaned = self._clean_list(daily_raw[key])
                if cleaned:
                    out["daily"][key] = cleaned
        return {"version": 2, "boards": out}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_name(self.path.name + ".tmp")
            temp.write_text(json.dumps(self.data, indent=2),
                            encoding="utf-8")
            os.replace(temp, self.path)
        except OSError:
            # A read-only home directory shouldn't take the game down.
            pass

    # -- board selection -------------------------------------------------- #

    def _board_list(self, board: str,
                    daily_key: str | None = None) -> list[dict[str, float | str]]:
        if board == "daily":
            key = daily_key or today_key()
            daily = self.data["boards"].setdefault("daily", {})
            return daily.setdefault(key, [])
        return self.data["boards"].setdefault(board, [])

    def set_board(self, board: str, daily_key: str | None = None) -> None:
        """Point the live ``entries`` property at another board."""
        self.board = board if board in MODES else "standard"
        self.daily_key = (daily_key or today_key()
                          if self.board == "daily" else None)
        self.entries = self._board_list(self.board, self.daily_key)
        if self._name_entries():
            self.save()

    def entries_for(self, board: str,
                    daily_key: str | None = None) -> list[dict[str, float | str]]:
        """Read-only view used by the score-screen tabs."""
        if board == "daily":
            return self.data["boards"].get("daily", {}).get(
                daily_key or today_key(), [])
        return self.data["boards"].get(board, [])

    @property
    def best(self) -> int:
        """Highest score on the selected board, or 0 when it is empty."""
        return int(self.entries[0]["score"]) if self.entries else 0

    def best_for(self, board: str, daily_key: str | None = None) -> int:
        entries = self.entries_for(board, daily_key)
        return int(entries[0]["score"]) if entries else 0

    # -- entries ---------------------------------------------------------- #

    def _name_entries(self) -> bool:
        """Give unnamed entries a handle; return True when any were added."""
        taken = {str(entry["name"]) for entry in self.entries if entry["name"]}
        added = False
        for entry in self.entries:
            if not entry["name"]:
                entry["name"] = random_name(taken)
                taken.add(str(entry["name"]))
                added = True
        return added

    @staticmethod
    def clean_entry(raw: object) -> dict[str, float | str] | None:
        if not isinstance(raw, dict):
            return None
        try:
            entry: dict[str, float | str] = {
                "name": clean_name(raw.get("name")),
                "score": max(0, int(raw["score"])),
                "wave": max(1, int(raw["wave"])),
                "avatars": max(0, int(raw["avatars"])),
                "bunker": float(raw["bunker"]),
                "accuracy": float(raw["accuracy"]),
            }
        except (KeyError, TypeError, ValueError):
            return None
        if not (math.isfinite(float(entry["bunker"]))
                and math.isfinite(float(entry["accuracy"]))):
            return None
        entry["bunker"] = round(clamp(float(entry["bunker"]), 0.0, 100.0), 2)
        entry["accuracy"] = round(clamp(float(entry["accuracy"]), 0.0, 100.0), 2)
        grade = str(raw.get("grade", "")).upper()[:1]
        entry["grade"] = grade if grade in ("S", "A", "B", "C", "D") else ""
        return entry

    def add(self, entry: dict[str, float | str]) -> int | None:
        """Insert a finished run into the selected board; return its rank."""
        cleaned = self.clean_entry(entry)
        if cleaned is None:
            return None
        if not cleaned["name"]:
            taken = {str(row["name"]) for row in self.entries if row["name"]}
            cleaned["name"] = random_name(taken)
        self.entries.append(cleaned)
        self.entries.sort(key=_score_order)
        del self.entries[LEADERBOARD_SIZE:]
        self.save()
        for rank, saved in enumerate(self.entries, start=1):
            if saved is cleaned:
                return rank
        return None

    def clear(self) -> int:
        """Erase the selected board; return how many entries were removed."""
        return self.clear_board(self.board, self.daily_key)

    def clear_board(self, board: str,
                    daily_key: str | None = None) -> int:
        if board == "daily":
            key = daily_key or today_key()
            removed = len(self.data["boards"].get("daily", {}).pop(key, []))
            if self.board == "daily" and self.daily_key == key:
                self.entries = self._board_list("daily", key)
        else:
            removed = len(self.data["boards"].get(board, []))
            self.data["boards"][board] = []
            if self.board == board:
                self.entries = self._board_list(board)
        self.save()
        return removed
