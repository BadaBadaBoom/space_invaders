"""Tunable constants, colours, and file paths for Space Invaders."""

from __future__ import annotations

import os
import sys
from pathlib import Path

WIDTH, HEIGHT = 800, 600
FPS = 60
FIELD_TOP = 64
CRT_DEFAULT = "medium"       # "off" | "low" | "medium" | "high"
CRT_INTENSITY = 1.0          # 0.0 = off, 1.0 = full preset strength
HUD_CRT_HEIGHT = 64          # top HUD strip is capped at medium while playing

BG_TOP = (8, 10, 26)
BG_BOTTOM = (18, 12, 34)
PLAYER_COLOR = (120, 255, 180)
SHIP_PALETTES = {
    "classic": PLAYER_COLOR,
    "ice": (140, 230, 255),
    "solar": (255, 210, 110),
    "violet": (230, 150, 255),
}
SHIP_PALETTE_LABELS = {
    "classic": "CLASSIC",
    "ice": "ICE",
    "solar": "SOLAR",
    "violet": "VIOLET",
}
PLAYER_BULLET_COLOR = (240, 255, 200)
ALIEN_BULLET_COLOR = (255, 120, 140)
UI_COLOR = (200, 210, 255)
UI_DIM = (110, 115, 160)
UI_RECORD = (255, 224, 140)   # the live BEST line under the top-left corner
OVERLAY_DIM = 190             # dark wash behind title, pause and help cards
SCORES_DIM = 220              # slightly heavier wash behind the leaderboard

LEFT_WALL = 40
RIGHT_WALL = WIDTH - 40
FLOOR_Y = HEIGHT - 28       # drawn floor line at the bottom of the arena
PLAYER_W, PLAYER_H = 46, 18
PLAYER_SPEED = 360.0
PLAYER_Y = FLOOR_Y - 44     # player sits just above the floor, inside the arena
LANDING_Y = PLAYER_Y - 10   # aliens crossing this line end the run

ALIEN_W, ALIEN_H = 34, 24
COLS, ROWS = 8, 4
GAP_X, GAP_Y = 18, 16
FORMATION_TOP = 84
FORMATION_LEFT = (WIDTH - (COLS * ALIEN_W + (COLS - 1) * GAP_X)) // 2
DROP_DISTANCE = 22
FORMATION_BASE_SPEED = 32.0     # px/s at full strength on wave 1
FORMATION_SPEED_RAMP = 0.16     # speed gained per wave
FORMATION_THINNING_SPEED = 150.0  # extra px/s as the fleet thins

# Wave scripts: named variations cycle on non-boss waves from wave 2.
WAVE_SCRIPT_CYCLE = ("pincer", "turret", "siege")
WAVE_SCRIPT_SHORT = {
    "pincer": "PINCER",
    "turret": "TURRET NEST",
    "siege": "BUNKER SIEGE",
}
WAVE_SCRIPT_DETAILS = {
    "pincer": "SHIELDERS HOLD THE CORRIDOR",
    "turret": "TURRETS LOCK ON · KEEP MOVING",
    "siege": "HEAVY FIRE · PROTECT THE BUNKERS",
}
PINCER_GAP = 54                 # central corridor between the two wings
TURRET_ROW = 0                  # turrets sit in the back row
TURRET_COLS = (1, 4, 6)
TURRET_FIRE_MIN, TURRET_FIRE_MAX = 2.6, 4.2
TURRET_AIM_TIME = 0.55          # telegraph before an aimed turret shot
TURRET_BULLET_SPEED = 300.0
TURRET_WAVE_SCALE = 0.72        # turret shot interval multiplier (lower = faster)
TURRET_POINTS_BONUS = 10
SHIELDER_ARMOR = 1              # extra hits a shielder absorbs
SHIELDER_POINTS_BONUS = 15
SIEGE_FIRE_SCALE = 0.65         # alien fire interval multiplier on siege waves

# Commander: a back-row priority target that speeds up ordinary fire.
COMMANDER_START_WAVE = 6
COMMANDER_ROW = 0
COMMANDER_COL = 3
COMMANDER_AURA_SCALE = 0.85     # ordinary fire interval while it lives
COMMANDER_BULLET_SCALE = 1.12   # ordinary bolt speed while it lives
COMMANDER_POINTS_BONUS = 25

# Bomber: drops slow, shootable mines that can crack bunkers.
BOMBER_START_WAVE = 8
BOMBER_ROW = ROWS // 2
BOMBER_COL = 5
BOMBER_FIRST_DROP = (2.0, 3.2)
BOMBER_DROP_MIN, BOMBER_DROP_MAX = 3.6, 5.8
BOMBER_WARN_TIME = 0.55
BOMBER_POINTS_BONUS = 20
MINE_SIZE = 18
MINE_FALL_SPEED = 65.0
MINE_LIFE = 7.0
MINE_MAX = 3
MINE_POINTS = 25

# Wave mutators: one per non-boss wave from wave 9.
MUTATOR_START_WAVE = 9
MUTATOR_CYCLE = ("frenzy", "overcharge", "convoy")
MUTATOR_LABELS = {
    "frenzy": "FRENZY",
    "overcharge": "OVERCHARGE",
    "convoy": "CONVOY",
}
MUTATOR_DETAILS = {
    "frenzy": "DIVES COME FASTER",
    "overcharge": "FASTER FIRE · KILLS PAY ×1.25",
    "convoy": "ESCORT SAUCER · GUARANTEED CAPSULE",
}
MUTATOR_FRENZY_DIVE_SCALE = 0.70
MUTATOR_OVERCHARGE_FIRE_SCALE = 0.85
MUTATOR_OVERCHARGE_SCORE_SCALE = 1.25
MUTATOR_CONVOY_UFO_DELAY = 0.35

TURRET_BULLET_COLOR = (255, 176, 92)
TURRET_CORE_COLOR = (255, 224, 150)
SHIELDER_COLOR = (140, 235, 255)
COMMANDER_COLOR = (255, 214, 120)
BOMBER_COLOR = (255, 132, 104)
MINE_COLOR = (255, 104, 88)

PLAYER_BULLET_SPEED = 620.0
ALIEN_BULLET_SPEED = 250.0
COLORBLIND_PLAYER_BULLET = (255, 236, 96)
COLORBLIND_ALIEN_BULLET = (86, 176, 255)
PLAYER_FIRE_COOLDOWN = 0.22
MAX_PLAYER_BULLETS = 3

# Dash: double-tap a direction for a short burst that ignores held movement.
DASH_TAP_WINDOW = 0.28       # seconds between taps that counts as a double-tap
DASH_SPEED = 900.0           # px/s during the burst
DASH_TIME = 0.14             # seconds of burst (900 x 0.14 = 126 px)
DASH_END_GRACE = 0.10        # post-burst i-frames so endpoint shots cannot clip
DASH_COOLDOWN = 1.2

# Screen shake: peak displacement in canvas pixels per trigger.  Overlapping
# shakes add together, up to SHAKE_MAX, and fade with SHAKE_DECAY (seconds).
SHAKE_DRIFTER = 6.0          # you shot a floating avatar
SHAKE_UFO = 8.0              # you brought down the mystery saucer
SHAKE_LIFE_LOST = 9.0        # the ship was hit
SHAKE_RECORD = 16.0         # half the fleet exploded: new high score
SHAKE_BANNER = 6.0           # held for as long as the record marquee rolls
SHAKE_BOSS_RAGE = 11.0       # the boss crosses into overdrive
SHAKE_MAX = 20.0
SHAKE_DECAY = 0.16

# Celebratory marquee when a run passes the board's best. Play is frozen
# while it is on screen.
RECORD_BANNER_TIME = 3.0
RECORD_BANNER_SCROLL = 190.0     # px/s of horizontal marquee travel

# Help / field guide pages, in order.
HELP_PAGES = ("CONTROLS", "ENEMIES", "WAVES", "BOSSES", "SCORING",
              "PROFILE", "SETTINGS")

# Flow beats: a short wave card freezes play between waves, while the
# game-over shade and the red hurt vignette fade in/out instead of popping.
WAVE_INTRO_TIME = 1.05           # regular wave card, seconds
WAVE_INTRO_BOSS_TIME = 1.35      # boss waves get a longer warning
GAMEOVER_FADE = 0.45             # seconds for the game-over overlay to fade in
GAMEOVER_ARTICLE_DELAY = 0.5     # seconds before ←/→ browse NASA stories
HURT_FLASH_TIME = 0.45           # red edge vignette after losing a life

# Feel: ship exhaust/muzzle feedback, kill chains, and backdrop crossfades.
MUZZLE_FLASH_TIME = 0.07
COMBO_WINDOW = 1.35             # seconds between kills that keeps a chain alive
CHAIN_MAX_MULTIPLIER = 8        # points cap while a kill chain is alive
WAVE_MEDAL_BONUSES = {"gold": 500, "silver": 250, "bronze": 100}
WAVE_MEDAL_SILVER_LOSS = 0.15   # max bunker fraction lost for silver
COVER_FADE_TIME = 0.55          # crossfade from the old cover to the new one

# Music: loop length multiplier.  Smaller values compose faster and use less
# memory, which makes the next-wave prefetch more reliable.  1.0 = full length.
MUSIC_SHORTEN = 0.75
# Music automatically ducks outside active play, then swells back on resume.
MUSIC_DUCK_FADE = 0.22           # seconds to reach a new duck level
MUSIC_DUCK_PAUSED = 0.35
MUSIC_DUCK_SCORES = 0.45
MUSIC_DUCK_GAMEOVER = 0.0

# Floating "+points" numbers: how long they live and how fast they rise.
POPUP_LIFE = 0.9
POPUP_RISE = 34.0

ROW_COLORS = [
    (255, 105, 180),  # front row
    (255, 200, 90),
    (120, 220, 255),
    (170, 150, 255),  # back row
]
ROW_POINTS = [30, 20, 15, 10]

GRADE_COLORS = {
    "S": (255, 225, 120),
    "A": (205, 230, 255),
    "B": (230, 170, 120),
    "C": (160, 195, 215),
    "D": (145, 150, 170),
}
GRADE_STARS = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}

# Destructible bunkers, built from a grid of small cells so they can erode.
SHIELDS = 4
SHIELD_COLS, SHIELD_ROWS, SHIELD_CELL = 22, 16, 3
SHIELD_W = SHIELD_COLS * SHIELD_CELL
SHIELD_H = SHIELD_ROWS * SHIELD_CELL
SHIELD_Y = FLOOR_Y - 148
SHIELD_TOP_COLOR = (150, 255, 195)
SHIELD_BOTTOM_COLOR = (55, 150, 115)
# The 1978 cabinet used a green gel over the bunkers and cannon, and a plain
# white phosphor for the invaders.
CLASSIC_GREEN = (0, 255, 0)
CLASSIC_WHITE = (255, 255, 255)
# Boss fights phase the bunkers out so the player has to dodge uncovered.
SHIELD_BLINK_INTERVAL = (2.2, 3.2)   # seconds between phase-outs
SHIELD_BLINK_TIME = 0.8              # seconds the bunkers stay gone

# Floating avatar hazards (one sprite sheet, six badges). Packaged builds
# carry a copy in assets/, while a local sheet in ~/avatars/ still wins.
def _avatar_sheet_path() -> Path:
    override = os.environ.get("SPACE_INVADERS_AVATARS")
    if override:
        return Path(override)
    home_sheet = Path.home() / "avatars" / "image_79efc5be.jpeg"
    if home_sheet.is_file():
        return home_sheet
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    bundled = base / "assets" / "avatars.jpg"
    return bundled if bundled.is_file() else home_sheet


AVATAR_SHEET = _avatar_sheet_path()
DRIFTER_SIZE = 39            # a little larger than an alien (34 x 24)
DRIFTER_SPEED_MIN, DRIFTER_SPEED_MAX = 70.0, 125.0
DRIFTER_SPAWN_DELAY = 2.2
DRIFTER_RESPAWN = 4.5
DRIFTER_LIFE = 10.0           # seconds before a badge fades out and pops
DRIFTER_POINTS = 100          # the most it pays, for a hit at spawn
DRIFTER_POINTS_MIN = 10       # the least, just before it fades away
# The badge limit is the wave number: 1 on wave 1, 2 on wave 2, and so on.

# Mystery UFO: a saucer that crosses the top of the arena on a timer.
UFO_Y = FIELD_TOP + 3
UFO_W, UFO_H = 46, 18
UFO_SPEED_MIN, UFO_SPEED_MAX = 70.0, 105.0
UFO_FIRST_DELAY = (10.0, 22.0)   # seconds before the first one of a run
UFO_RESPAWN = 25.0               # seconds between appearances
UFO_POINTS = (50, 100, 150, 300)
UFO_COLOR = (214, 228, 255)
UFO_LIGHT = (255, 150, 80)

# Power-up capsules dropped by destroyed aliens and caught with the ship.
POWERUP_DROP_CHANCE = 0.07
POWERUP_FALL_SPEED = 95.0
POWERUP_SIZE = 18
POWERUP_RAPID_SCALE = 0.4     # fire cooldown multiplier while rapid is on
POWERUP_RAPID_TIME = 8.0
POWERUP_TRIPLE_TIME = 10.0
POWERUP_KINDS = ("rapid", "triple", "repair")
POWERUP_WEIGHTS = (40, 35, 25)
POWERUP_COLORS = {
    "rapid": (255, 205, 90),
    "triple": (120, 220, 255),
    "repair": (150, 255, 195),
}
POWERUP_LABELS = {
    "rapid": "FASTER FIRE",
    "triple": "THREE-WAY SHOT",
    "repair": "REBUILDS BUNKERS",
}

# Dive-bombers: every so often one formation alien peels off to kamikaze.
DIVE_FIRST_DELAY = (4.0, 7.5)
DIVE_INTERVAL = (5.0, 8.5)
DIVE_MIN_ALIVE = 8          # don't dive when the wave is nearly cleared
DIVE_MAX_GROUP = 5          # wave 5+ can send this many kamikazes at once
DIVE_SPEED_X = 220.0
DIVE_START_VY = 110.0
DIVE_MAX_VY = 330.0
DIVE_ACCEL = 240.0
DIVE_TURN = 2.5             # how quickly a dive turns toward the ship

# Boss wave: every fifth wave a single wide machine replaces the formation.
# The three machines rotate Sentinel -> Hive -> Dreadnought.
BOSS_EVERY = 5
BOSS_W, BOSS_H = 132, 58
BOSS_Y = FORMATION_TOP + 12
BOSS_ENTRY_TIME = 1.0        # seconds for the hull to slide down into place
BOSS_SWAY = 46.0            # pixels either side of centre while it hovers
BOSS_SWAY_SPEED = 0.55      # radians per second
BOSS_HP_BASE = 30
BOSS_HP_STEP = 12
BOSS_SCORE_BASE = 1000
BOSS_SCORE_STEP = 250
BOSS_FIRE_MIN, BOSS_FIRE_MAX = 1.4, 2.2
BOSS_RAGE_FIRE_SCALE = 0.72  # volley interval multiplier below half health
BOSS_RAGE_SWAY_SCALE = 1.35  # sway speed multiplier below half health
BOSS_VOLLEY_SPEED = 250.0
BOSS_COLOR = (238, 120, 190)
BOSS_DARK = (58, 26, 62)
BOSS_LIGHT = (255, 210, 120)

BOSS_CYCLE = ("sentinel", "hive", "dreadnought")
BOSS_LABELS = {
    "sentinel": "SENTINEL",
    "hive": "HIVE",
    "dreadnought": "DREADNOUGHT",
}
BOSS_HP_SCALE = {"sentinel": 1.0, "hive": 0.90, "dreadnought": 1.15}
BOSS_MODULE_HP = {"gun": 5, "sac": 4, "cannon": 6}
BOSS_MODULE_POINTS = {"gun": 150, "sac": 150, "cannon": 200}
BOSS_MODULE_LABELS = {"gun": "GUN POD", "sac": "SPAWN SAC", "cannon": "RAIL CANNON"}
BOSS_MODULE_PLURALS = {"gun": "PODS", "sac": "SACS", "cannon": "RAILS"}
BOSS_MODULE_HINTS = {
    "sentinel": "SHOOT THE GUN PODS",
    "hive": "SHOOT THE SPAWN SACS",
    "dreadnought": "SHOOT THE RAIL CANNONS",
}
BOSS_MODULE_COLORS = {
    "gun": (255, 196, 120),
    "sac": (255, 120, 180),
    "cannon": (170, 210, 255),
}
# Offset, width, height for each boss's optional weak-point modules.
BOSS_MODULE_LAYOUTS = {
    "sentinel": (
        ("gun", 4, 24, 24, 18),
        ("gun", BOSS_W - 28, 24, 24, 18),
    ),
    "hive": (
        ("sac", 16, 10, 26, 22),
        ("sac", 53, 7, 26, 22),
        ("sac", 90, 10, 26, 22),
    ),
    "dreadnought": (
        ("cannon", 2, 26, 30, 22),
        ("cannon", BOSS_W - 32, 26, 30, 22),
    ),
}
HIVE_COLOR = (220, 150, 80)
HIVE_DARK = (56, 30, 20)
HIVE_LIGHT = (255, 220, 140)
HIVE_SAC_COLOR = (255, 120, 180)
HIVE_BULLET_COLOR = (210, 120, 255)
HIVE_DIVE_SCALE = 0.82
BOSS_BULLET_COLOR = (255, 220, 120)
DREAD_COLOR = (120, 160, 220)
DREAD_DARK = (20, 28, 52)
DREAD_LIGHT = (230, 240, 255)
DREAD_CORE = (255, 90, 90)
DREAD_BULLET_COLOR = (255, 120, 120)
DREAD_RAIL_SPEED = 330.0
SHAKE_BOSS_MODULE = 5.0

# NASA story card on the game-over screen.
NEWS_URL = "https://www.nasa.gov/news/recently-published/"
NEWS_TIMEOUT = 8.0
STORY_IMAGE_W, STORY_IMAGE_H = 320, 180

# Persistent high-score table.
LEADERBOARD_SIZE = 100
LEADERBOARD_ROWS = 15        # visible rows on the scores screen
SCORES_FILE = Path(os.environ.get(
    "SPACE_INVADERS_SCORES",
    Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    / "space_invaders" / "leaderboard.json",
)).expanduser()


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
