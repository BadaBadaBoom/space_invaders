#!/usr/bin/env python3
"""Direct and record a deterministic 30-second gameplay trailer.

The game is rendered from its real 800x600 canvas, presented with the game's
own widescreen bezel, displayed fullscreen on the focused monitor, and piped
frame-by-frame into ffmpeg.  Game audio stays muted; a track from the game's
own synth is muxed in afterwards.
"""

from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np
import pygame

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from assets import make_pulp_background  # noqa: E402
from config import (  # noqa: E402
    ALIEN_BULLET_SPEED,
    ALIEN_W,
    BOSS_H,
    BOSS_W,
    BOSS_Y,
    HEIGHT,
    PLAYER_BULLET_SPEED,
    PLAYER_W,
    UFO_Y,
    WIDTH,
)
from crt import CrtOverlay  # noqa: E402
from entities import Bullet, Drifter, Mine, PowerUp, Ufo  # noqa: E402
from game import Game  # noqa: E402
from leaderboard import Leaderboard  # noqa: E402
from modes import today_key  # noqa: E402

FPS = 30
DURATION = 30.0
OUT_W, OUT_H = 1920, 1080
GAME_TITLE = "STARFALL INVASION"
GAME_TAGLINE = "THE STARS ARE FALLING"
SCENES = (
    ("title", 2.5),
    ("standard", 5.0),
    ("help", 4.0),
    ("scores", 4.0),
    ("classic", 5.0),
    ("boss", 5.0),
    ("end", 4.5),
)
NAMES = (
    "YETI", "BONK", "PICKLE", "WOMBAT", "TOAST", "GNOME", "SPUD", "KAZOO",
    "MOTHMAN", "BISCUIT", "WALRUS", "GOBLIN", "TATER", "ZORP", "NUGGET",
    "BAGEL", "SQUID", "PLONK", "FAIRY", "DRAGON", "TROLL", "PANCAKE",
    "ROBOT", "GRAVY", "CHEESE", "GOOSE", "IMP", "PUDDING", "WAFFLE",
    "COOKIE", "VAMPIRE", "TOFU", "LEEK", "BANJO", "GOURD", "OTTER",
)
GRADES = ("S", "A", "A", "B", "B", "A", "S", "C")
SETTINGS = {
    "palette": "ice",
    "shake": 0.55,
    "flashes": True,
    "colorblind": False,
}


def run(command: list[str], **kwargs) -> None:
    subprocess.run(command, check=True, **kwargs)


def make_demo_board(path: Path) -> Leaderboard:
    board = Leaderboard(path)
    for i in range(18):
        standard = {
            "name": NAMES[(i * 2) % len(NAMES)],
            "score": 24000 - i * 450,
            "wave": max(1, 12 - i // 3),
            "avatars": (i * 3) % 11,
            "bunker": 82.0 - i * 2.4,
            "accuracy": 91.0 - (i % 7) * 4.5,
            "grade": GRADES[i % len(GRADES)],
        }
        classic = {
            "name": NAMES[(i * 2 + 1) % len(NAMES)],
            "score": 23600 - i * 420,
            "wave": max(1, 10 - i // 3),
            "avatars": 0,
            "bunker": 88.0 - i * 2.1,
            "accuracy": 89.0 - (i % 5) * 5.0,
            "grade": GRADES[(i + 2) % len(GRADES)],
        }
        board.record("standard", standard)
        board.record("classic", classic)
    return board


def new_game(seed: int, mode: str, board: Leaderboard,
             palette: str = "ice") -> Game:
    settings = dict(SETTINGS)
    settings["palette"] = palette
    game = Game(seed=seed, mode=mode, leaderboard=board, settings=settings)
    game.start()
    game.shutdown()
    game.cover_prefetcher = None
    game.pulp_bg = make_pulp_background(game.rng)
    return game


def role_alien(game: Game, index: int, role: str) -> None:
    if index < len(game.aliens):
        game.aliens[index].role = role
        if role == "shielder":
            game.aliens[index].armor = 1


def stage_standard(board: Leaderboard) -> Game:
    game = new_game(21, "standard", board, "ice")
    game.wave = 8
    game.spawn_wave()
    game.wave_intro_time = 0.0
    game.score = 18240
    game.lives = 4
    game.combo = 7
    game.combo_time = 1.2
    game.best_chain = 7
    game.wave_best_chain = 7
    game.record_to_beat = 10 ** 9   # don't stop the scene for a record
    game.player.x = 403
    game.player.rapid = 8.0
    game.player.triple = 10.0

    # Show every archetype marker in one frame: brackets, a shield plate,
    # a commander crown and a bomber's bay lights.
    role_alien(game, 9, "turret")
    role_alien(game, 20, "shielder")
    role_alien(game, 29, "commander")
    role_alien(game, 26, "bomber")
    turret = game.aliens[9]
    turret.charge = 0.35
    turret.aim_x = game.player.x + PLAYER_W / 2
    turret.aim_y = game.player.y + 20

    # These are real bullets: the normal update loop will move them, erode
    # bunkers, hurt the player and register alien kills.  The lane at x=426
    # passes through the gap between the second and third bunkers.
    game.player_bullets = [
        Bullet(424, 350, -PLAYER_BULLET_SPEED, True),
        Bullet(424, 460, -PLAYER_BULLET_SPEED, True),
    ]
    game.alien_bullets = [
        Bullet(480, 350, ALIEN_BULLET_SPEED, False),   # bunker hit
        Bullet(320, 330, ALIEN_BULLET_SPEED * 0.9, False),  # bunker hit
        Bullet(426, 300, ALIEN_BULLET_SPEED, False),   # player hit
    ]
    game.powerups = [
        PowerUp("rapid", 330, 260),
        PowerUp("triple", 600, 280),
        PowerUp("repair", 500, 215),
    ]
    if game.avatar_tiles:
        for index, (x, y, vx, vy) in enumerate((
                (180, 410, 90, -55), (620, 300, -80, 60))):
            image, palette = game.avatar_tiles[index % len(game.avatar_tiles)]
            game.drifters.append(Drifter(image, palette, x, y, vx, vy))
    game.drifter_timer = 99.0
    game.ufo = Ufo(x=380, y=UFO_Y, vx=90, points=300)
    return game


def stage_classic(board: Leaderboard) -> Game:
    game = new_game(22, "classic", board, "classic")
    game.wave = 4
    game.spawn_wave()
    game.wave_intro_time = 0.0
    game.score = 12480
    game.lives = 3
    game.record_to_beat = 10 ** 9
    game.player.x = 403
    game.player_bullets = [
        Bullet(424, 420, -PLAYER_BULLET_SPEED, True),
    ]
    game.alien_bullets = [
        Bullet(480, 350, ALIEN_BULLET_SPEED, False),
        Bullet(320, 330, ALIEN_BULLET_SPEED * 0.9, False),
        Bullet(426, 300, ALIEN_BULLET_SPEED, False),
    ]
    game.ufo = Ufo(x=480, y=UFO_Y, vx=-78, points=300)
    return game


def stage_boss(board: Leaderboard) -> Game:
    game = new_game(23, "standard", board, "solar")
    game.wave = 15
    game.spawn_wave()
    game.wave_intro_time = 0.0
    game.boss_entry = 0.0
    game.boss.y = BOSS_Y
    game.score = 48620
    game.lives = 5
    game.combo = 8
    game.combo_time = 1.4
    game.best_chain = 8
    game.record_to_beat = 10 ** 9
    game.shield_blink_wait = 999.0
    game.player.rapid = 8.0
    game.player.triple = 10.0
    # Give the ship enough HP to survive the shot and show the bar draining.
    game.boss.max_hp *= 4
    game.boss.hp = game.boss.max_hp
    game.boss_ghost_hp = game.boss.max_hp
    game.player_bullets = [
        Bullet(400, 380, -PLAYER_BULLET_SPEED, True),
        Bullet(410, 300, -PLAYER_BULLET_SPEED, True),
    ]
    for i in range(7):
        game.alien_bullets.append(Bullet(
            game.boss.x + 22 + i * 14, game.boss.y + BOSS_H + 16,
            ALIEN_BULLET_SPEED * 1.3, False, kind="boss"))
    game.alien_bullets.append(Bullet(
        game.boss.x + BOSS_W / 2, game.boss.y + BOSS_H - 4,
        ALIEN_BULLET_SPEED * 1.1, False, kind="heavy"))
    game.alien_bullets.append(Bullet(
        WIDTH / 2 - 3, 330, ALIEN_BULLET_SPEED, False, kind="boss"))
    game.mines = [Mine(240, 450), Mine(590, 500)]
    return game


def stage_title(board: Leaderboard) -> Game:
    game = Game(seed=24, mode="standard", leaderboard=board,
                settings=dict(SETTINGS))
    game.state = "title"
    game.shutdown()
    game.cover_prefetcher = None
    game.pulp_bg = make_pulp_background(game.rng)
    return game


def stage_scores(board: Leaderboard) -> Game:
    game = Game(seed=25, leaderboard=board, settings=dict(SETTINGS))
    game.shutdown()
    game.cover_prefetcher = None
    game.state = "scores"
    game.score_return_state = "title"
    game.scores_board = "daily"
    game.scores_daily_key = today_key()
    game.score_scroll = 0
    game.clear_armed = False
    return game


def lane_clear(game: Game, x: float) -> bool:
    """True when a player bolt can pass the bunkers at x."""
    if not getattr(game, "shields_active", True):
        return True
    for shield in game.shields:
        if x < shield.x - 3 or x > shield.x + shield.width + 3:
            continue
        c0 = max(0, min(shield.cols - 1,
                        int((x - 3 - shield.x) // shield.cell)))
        c1 = max(0, min(shield.cols - 1,
                        int((x + 3 - shield.x) // shield.cell)))
        for row in range(shield.rows):
            for col in range(c0, c1 + 1):
                if shield.cells[row][col]:
                    return False
    return True


def choose_target(game: Game) -> float | None:
    """Pick a low alien with a clear firing lane, like the playtest bot."""
    if game.boss is not None:
        return game.boss.x + BOSS_W / 2
    candidates = [a for a in game.aliens if a.alive and not a.diving]
    if not candidates:
        return None
    clear = [a for a in candidates
             if lane_clear(game, a.x + ALIEN_W / 2)]
    target = max(clear or candidates, key=lambda alien: alien.y)
    return target.x + ALIEN_W / 2


def bot_input(game: Game) -> tuple[int, bool]:
    target = choose_target(game)
    if target is None:
        return 0, False
    diff = target - game.player.center_x
    move = 0 if abs(diff) < 4 else (1 if diff > 0 else -1)
    return move, abs(diff) <= 9


def boss_input(game: Game, t: float) -> tuple[int, bool]:
    """Sweep across the capital ship while keeping the guns on target."""
    if game.boss is None:
        return bot_input(game)
    target = game.boss.x + BOSS_W / 2 + math.sin(t * 1.25) * 42
    diff = target - game.player.center_x
    move = 0 if abs(diff) < 4 else (1 if diff > 0 else -1)
    return move, abs(diff) <= 16


def drive_real_frame(game: Game, dt: float, move: int, fire: bool) -> None:
    """Run the actual update loop, then its presentation effects."""
    game.update(dt, move, fire)
    if game.state != "playing":
        # Keep the trailer shot alive if the staged fight lands three hits.
        game.state = "playing"
        game.lives = max(1, game.lives)
        game.player.invulnerable = 2.0
        game.wave_intro_time = 0.0
    game.update_effects(dt)
    game.update_feedback(dt)


def update_standard(game: Game, dt: float, t: float) -> None:
    move, fire = bot_input(game)
    # Rapid + triple would otherwise clear most of the rack during the shot.
    clock = getattr(game, "_trailer_shot_clock", 0.0) + dt
    if fire and clock >= 0.55:
        clock = 0.0
    else:
        fire = False
    game._trailer_shot_clock = clock
    drive_real_frame(game, dt, move, fire)


def update_classic(game: Game, dt: float, t: float) -> None:
    move, fire = bot_input(game)
    drive_real_frame(game, dt, move, fire)


def update_boss(game: Game, dt: float, t: float) -> None:
    move, fire = boss_input(game, t)
    drive_real_frame(game, dt, move, fire)


def draw_game(game: Game, frame: pygame.Surface, elapsed: float,
              crt: CrtOverlay, caption: str, colour: tuple[int, int, int],
              with_crt: bool = True) -> None:
    game.draw(game.canvas)
    if with_crt:
        crt.apply_inplace(game.canvas, elapsed)
    game.present(frame)
    draw_caption(frame, caption, colour)


def draw_caption(frame: pygame.Surface, text: str,
                 colour: tuple[int, int, int]) -> None:
    font = caption_font()
    label = font.render(text, True, colour)
    panel = pygame.Rect(28, 30, label.get_width() + 20, label.get_height() + 14)
    pygame.draw.rect(frame, (7, 10, 24), panel, border_radius=4)
    pygame.draw.rect(frame, (*colour, 255), panel, 1, border_radius=4)
    frame.blit(label, (38, 36))


def caption_font() -> pygame.font.Font:
    global _CAPTION_FONT
    if _CAPTION_FONT is None:
        _CAPTION_FONT = pygame.font.SysFont(
            "dejavusansmono,monospace", 20, bold=True)
    return _CAPTION_FONT


_CAPTION_FONT: pygame.font.Font | None = None


def draw_opening_card(frame: pygame.Surface, t: float, game: Game) -> None:
    """A cinematic title card over one of the game's painted covers."""
    if game.pulp_bg is not None:
        frame.blit(pygame.transform.smoothscale(
            game.pulp_bg, (OUT_W, OUT_H)), (0, 0))
        shade = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
        shade.fill((3, 5, 14, 154))
        frame.blit(shade, (0, 0))
    else:
        frame.fill((5, 8, 20))
    star = random.Random(14)
    for _ in range(120):
        x = star.randrange(OUT_W)
        y = star.randrange(OUT_H)
        shade = star.randrange(65, 210)
        pygame.draw.rect(frame, (shade, shade, min(255, shade + 25)),
                         (x, y, 1 + (shade > 150), 1 + (shade > 170)))
    if _END_SPRITES:
        for index in range(5):
            sprite = _END_SPRITES[(0, 1, 2, 1, 0)[index]]
            bob = math.sin(t * 2.2 + index * 0.7) * 5
            x = OUT_W // 2 - 430 + index * 215
            frame.blit(sprite, (x, 178 + bob))

    title_font = pygame.font.SysFont(
        "dejavusansmono,monospace", 108, bold=True)
    tagline_font = pygame.font.SysFont(
        "dejavusansmono,monospace", 27, bold=True)
    small_font = pygame.font.SysFont("dejavusansmono,monospace", 17)
    top = small_font.render("A BADABADABOOM PRODUCTION", True, (150, 165, 205))
    frame.blit(top, (OUT_W // 2 - top.get_width() // 2, 100))
    title = title_font.render(GAME_TITLE, True, (255, 242, 202))
    frame.blit(title, (OUT_W // 2 - title.get_width() // 2, 390))
    pygame.draw.line(frame, (255, 218, 120), (540, 540), (1380, 540), 2)
    tagline = tagline_font.render(GAME_TAGLINE, True, (255, 218, 120))
    frame.blit(tagline, (OUT_W // 2 - tagline.get_width() // 2, 575))
    note = small_font.render(
        "STANDARD  ·  CLASSIC  ·  DAILY  ·  BOSSES  ·  FIELD GUIDE",
        True, (145, 160, 200))
    frame.blit(note, (OUT_W // 2 - note.get_width() // 2, 640))


def draw_end_card(frame: pygame.Surface, t: float) -> None:
    """Movie-trailer credits for the game's cast and crew."""
    frame.fill((5, 8, 20))
    star = random.Random(6)
    for _ in range(180):
        x = star.randrange(OUT_W)
        y = star.randrange(OUT_H)
        shade = star.randrange(45, 190)
        pygame.draw.rect(frame, (shade, shade, min(255, shade + 30)),
                         (x, y, 1 + (shade > 130), 1 + (shade > 150)))
    glow = pygame.Surface((OUT_W, 340), pygame.SRCALPHA)
    for y in range(340):
        alpha = int(32 * (1 - abs(y - 170) / 170))
        pygame.draw.line(glow, (20, 80, 100, alpha), (0, y), (OUT_W, y))
    frame.blit(glow, (0, 40))

    tiny = pygame.font.SysFont("dejavusansmono,monospace", 17)
    head = pygame.font.SysFont("dejavusansmono,monospace", 21, bold=True)
    name = pygame.font.SysFont("dejavusansmono,monospace", 25)
    title_font = pygame.font.SysFont(
        "dejavusansmono,monospace", 82, bold=True)
    tag_font = pygame.font.SysFont(
        "dejavusansmono,monospace", 26, bold=True)
    cta = pygame.font.SysFont("dejavusansmono,monospace", 31, bold=True)
    url_font = pygame.font.SysFont("dejavusansmono,monospace", 23)

    top = tiny.render("A BADABADABOOM PRODUCTION", True, (145, 160, 200))
    frame.blit(top, (OUT_W // 2 - top.get_width() // 2, 48))
    title = title_font.render(GAME_TITLE, True, (255, 242, 202))
    frame.blit(title, (OUT_W // 2 - title.get_width() // 2, 92))
    tagline = tag_font.render(GAME_TAGLINE, True, (255, 218, 120))
    frame.blit(tagline, (OUT_W // 2 - tagline.get_width() // 2, 190))
    pygame.draw.line(frame, (255, 218, 120), (530, 244), (1390, 244), 2)

    left_x, right_x = 610, 1310
    y = 286
    for text, font, colour in (
            ("STARRING", head, (255, 218, 120)),
            ("THE LAST PILOT", name, (240, 245, 255)),
            ("THE SQUID", name, (240, 245, 255)),
            ("THE CRAB & THE OCTOPUS", name, (240, 245, 255)),
            ("THE ROAMERS", name, (240, 245, 255)),
            ("THE CAPITAL SHIPS", name, (240, 245, 255))):
        label = font.render(text, True, colour)
        frame.blit(label, (left_x - label.get_width() // 2, y))
        y += 39
    y = 286
    for text, font, colour in (
            ("DIRECTED BY", head, (255, 218, 120)),
            ("PROCEDURAL CHAOS", name, (240, 245, 255)),
            ("MUSIC BY", head, (255, 218, 120)),
            ("THE SYNTH ENGINE", name, (240, 245, 255)),
            ("COVER ART BY", head, (255, 218, 120)),
            ("1960s PULP", name, (240, 245, 255))):
        label = font.render(text, True, colour)
        frame.blit(label, (right_x - label.get_width() // 2, y))
        y += 39

    cast = tiny.render(
        "WITH TURRETS · SHIELDERS · COMMANDERS · BOMBERS · MINES",
        True, (145, 160, 200))
    frame.blit(cast, (OUT_W // 2 - cast.get_width() // 2, 535))

    play = cta.render("PLAY FREE ON GITHUB", True, (255, 218, 120))
    url = url_font.render("github.com/BadaBadaBoom/space_invaders",
                          True, (150, 225, 255))
    plate = tiny.render("WINDOWS  ·  macOS  ·  LINUX", True, (150, 160, 200))
    sig = tiny.render("A 30-SECOND TRAILER", True, (90, 100, 140))
    frame.blit(play, (OUT_W // 2 - play.get_width() // 2, 700))
    frame.blit(url, (OUT_W // 2 - url.get_width() // 2, 750))
    frame.blit(plate, (OUT_W // 2 - plate.get_width() // 2, 795))
    frame.blit(sig, (OUT_W // 2 - sig.get_width() // 2, 840))


_END_SPRITES: list[pygame.Surface] = []


def prepare_end_sprites(game: Game) -> None:
    del _END_SPRITES[:]
    for row in (0, 1, 3):
        sprite = game.classic_invader_sprite(row, 0)
        _END_SPRITES.append(pygame.transform.scale(
            sprite, (sprite.get_width() * 3, sprite.get_height() * 3)))


def pick_music_offset(path: Path, duration: float) -> float:
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        samples = np.frombuffer(
            handle.readframes(handle.getnframes()), dtype=np.int16)
    samples = samples.astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    track_duration = len(samples) / rate
    if track_duration <= duration + 0.5:
        return 0.0
    step = max(1, int(rate * 0.5))
    rms = np.array([
        float(np.sqrt(np.mean(samples[i:i + step] ** 2)))
        for i in range(0, len(samples) - step, step)
    ])
    span = int(duration / 0.5)
    best_start, best_energy = 0.0, -1.0
    for start in range(0, max(0, len(rms) - span) + 1):
        energy = float(rms[start:start + span].mean())
        if energy > best_energy:
            best_start, best_energy = start * 0.5, energy
    return best_start


def generate_music(path: Path, genre: str) -> None:
    run([sys.executable, str(ROOT / "main.py"),
         "--export-music", str(path), "--export-genre", genre], cwd=ROOT)


def render_trailer(args) -> Path:
    if shutil.which("hyprctl") and args.monitor:
        subprocess.run(
            ["hyprctl", "dispatch", "focusmonitor", args.monitor],
            check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pygame.init()
    pygame.display.set_caption(f"{GAME_TITLE} — Trailer")
    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.mouse.set_visible(False)
    clock = pygame.time.Clock()
    print(f"display {screen.get_size()} on {args.monitor or 'current monitor'}")

    board_dir = tempfile.TemporaryDirectory(prefix="si_trailer_")
    board = make_demo_board(Path(board_dir.name) / "scores.json")
    title = stage_title(board)
    standard = stage_standard(board)
    classic = stage_classic(board)
    boss = stage_boss(board)
    scores = stage_scores(board)
    prepare_end_sprites(classic)
    crt = CrtOverlay((WIDTH, HEIGHT), preset="low", intensity=0.85)
    frame = pygame.Surface((OUT_W, OUT_H))

    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    silent = output.with_name(output.stem + ".silent.mp4")
    command = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "medium",
        "-crf", "20", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(silent),
    ]
    print("encoding video frames…")
    proc = subprocess.Popen(command, stdin=subprocess.PIPE)
    total = int(DURATION * FPS)
    frame_index = 0
    try:
        for index in range(total):
            elapsed = index / FPS
            scene, local = scene_at(elapsed)
            if scene == "title":
                draw_opening_card(frame, local, title)
            elif scene == "standard":
                update_standard(standard, 1 / FPS, local)
                standard.state = "playing"
                draw_game(standard, frame, elapsed, crt, "STANDARD MODE",
                          (140, 220, 255))
            elif scene == "help":
                standard.state = "help"
                standard.help_page = (1, 2, 3, 4)[min(3, int(local))]
                draw_game(standard, frame, elapsed, crt, "FIELD GUIDE",
                          (255, 220, 120), with_crt=False)
            elif scene == "scores":
                if local < 1.6:
                    board_name = "daily"
                    scores.scores_daily_key = today_key()
                    caption = "DAILY LEADERBOARD"
                elif local < 2.8:
                    board_name = "standard"
                    scores.scores_daily_key = None
                    caption = "STANDARD TOP 100"
                else:
                    board_name = "classic"
                    scores.scores_daily_key = None
                    caption = "CLASSIC TOP 100"
                scores.scores_board = board_name
                scores.state = "scores"
                draw_game(scores, frame, elapsed, crt, caption,
                          (255, 220, 120), with_crt=False)
            elif scene == "classic":
                update_classic(classic, 1 / FPS, local)
                classic.state = "playing"
                draw_game(classic, frame, elapsed, crt, "CLASSIC MODE",
                          (0, 255, 0))
            elif scene == "boss":
                update_boss(boss, 1 / FPS, local)
                boss.state = "playing"
                draw_game(boss, frame, elapsed, crt, "CAPITAL SHIP",
                          (255, 110, 150))
            else:
                draw_end_card(frame, local)
            apply_fade(frame, scene, local)
            if frame_index == int(22.0 * FPS):
                pygame.image.save(frame, output.with_name("trailer_poster.png"))
            if proc.stdin is None:
                raise RuntimeError("ffmpeg stdin disappeared")
            proc.stdin.write(pygame.image.tobytes(frame, "RGB"))
            shown = frame
            if screen.get_size() != (OUT_W, OUT_H):
                shown = pygame.transform.smoothscale(frame, screen.get_size())
            screen.blit(shown, (0, 0))
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (
                        event.type == pygame.KEYDOWN
                        and event.key == pygame.K_ESCAPE):
                    raise KeyboardInterrupt
            clock.tick(FPS)
            frame_index += 1
    finally:
        if proc.stdin is not None:
            proc.stdin.close()
        result = proc.wait()
        if result != 0:
            raise SystemExit(f"ffmpeg failed with exit code {result}")

    if getattr(args, "no_music", False):
        shutil.copy2(silent, output)
    else:
        music = Path(args.music) if args.music else (
            Path(tempfile.gettempdir()) / "space_invaders_trailer_music.wav")
        if not music.is_file():
            print(f"composing {args.genre} music…")
            generate_music(music, args.genre)
        offset = pick_music_offset(music, DURATION)
        print(f"muxing music from {offset:.1f}s…")
        fade_out = DURATION - 1.8
        run([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(silent),
            "-stream_loop", "-1", "-i", str(music),
            "-filter_complex",
            (f"[1:a]atrim=start={offset:.2f}:duration={DURATION},"
             "asetpts=PTS-STARTPTS,"
             f"afade=t=in:st=0:d=0.6,"
             f"afade=t=out:st={fade_out:.2f}:d=1.8,"
             "volume=0.85[a]"),
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-t", str(DURATION),
            "-metadata", f"title={GAME_TITLE} — 30-second trailer",
            "-movflags", "+faststart", str(output),
        ])
    poster_png = output.with_name("trailer_poster.png")
    poster_jpg = Path(args.poster)
    if poster_png.is_file():
        run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(poster_png),
            "-q:v", "2", str(poster_jpg),
        ])
        poster_png.unlink()
    silent.unlink(missing_ok=True)
    print(f"wrote {output} ({output.stat().st_size / 1024 / 1024:.1f} MiB)")
    if poster_jpg.is_file():
        print(f"wrote {poster_jpg}")
    for game in (title, standard, classic, boss, scores):
        game.shutdown()
    pygame.quit()
    board_dir.cleanup()
    return output


def scene_at(elapsed: float) -> tuple[str, float]:
    start = 0.0
    for name, length in SCENES:
        if elapsed < start + length:
            return name, elapsed - start
        start += length
    return SCENES[-1][0], SCENES[-1][1]


def apply_fade(frame: pygame.Surface, scene: str,
               local: float) -> None:
    length = dict(SCENES)[scene]
    alpha = 0
    if local < 0.20:
        alpha = int(255 * (1 - local / 0.20))
    elif local > length - 0.20:
        alpha = int(255 * ((local - (length - 0.20)) / 0.20))
    if scene == "end" and local > length - 1.0:
        alpha = max(alpha, int(255 * ((local - (length - 1.0)) / 1.0)))
    if alpha > 0:
        veil = pygame.Surface((OUT_W, OUT_H))
        veil.fill((0, 0, 0))
        veil.set_alpha(min(255, alpha))
        frame.blit(veil, (0, 0))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(
        ROOT / "docs" / "trailer" / "space_invaders_trailer.mp4"))
    parser.add_argument("--poster", default=str(
        ROOT / "docs" / "trailer" / "space_invaders_trailer.jpg"))
    parser.add_argument("--monitor", default="eDP-1",
                        help="Hyprland monitor name to focus")
    parser.add_argument("--music", default="",
                        help="existing WAV to use instead of composing one")
    parser.add_argument("--genre", default="synthwave")
    parser.add_argument("--no-music", action="store_true")
    args = parser.parse_args()
    try:
        render_trailer(args)
    except KeyboardInterrupt:
        print("trailer cancelled")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
