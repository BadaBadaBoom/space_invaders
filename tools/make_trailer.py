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

from assets import load_avatar_tiles, make_pulp_background  # noqa: E402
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
GAME_TITLE = "FACE MASQUERADERS"
GAME_TAGLINE = "THEY CAME TO MASQUERADE. THEY STAYED TO INVADE."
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


_PULP_FACES: list[pygame.Surface] = []


def _outlined_text(font: pygame.font.Font, text: str,
                   fill: tuple[int, int, int],
                   outline: tuple[int, int, int],
                   width: int = 2) -> pygame.Surface:
    base = font.render(text, True, fill)
    out = font.render(text, True, outline)
    surface = pygame.Surface((base.get_width() + width * 2,
                              base.get_height() + width * 2),
                             pygame.SRCALPHA)
    for dx in range(-width, width + 1, max(1, width)):
        for dy in range(-width, width + 1, max(1, width)):
            surface.blit(out, (dx + width, dy + width))
    surface.blit(base, (width, width))
    return surface


def _masked_face(surface: pygame.Surface, cx: int, cy: int,
                 size: int, face_index: int) -> None:
    if _PULP_FACES:
        face = _PULP_FACES[face_index % len(_PULP_FACES)]
        face = pygame.transform.smoothscale(face, (size, size))
        rect = face.get_rect(center=(cx, cy))
        surface.blit(face, rect)
    else:
        pygame.draw.circle(surface, (100, 180, 170), (cx, cy), size // 2)
        pygame.draw.circle(surface, (245, 225, 180), (cx, cy),
                           size // 2, 3)
    pygame.draw.circle(surface, (236, 196, 116), (cx, cy),
                       size // 2 + 4, 3)
    mask_w, mask_h = int(size * 0.68), int(size * 0.24)
    mask = pygame.Rect(cx - mask_w // 2, cy - int(size * 0.10),
                       mask_w, mask_h)
    pygame.draw.ellipse(surface, (12, 12, 18), mask)
    pygame.draw.ellipse(surface, (236, 196, 116), mask, 2)
    pygame.draw.line(surface, (236, 196, 116),
                     (mask.left + 8, mask.centery),
                     (mask.right - 8, mask.centery), 1)
    for dx in (-mask_w // 4, mask_w // 4):
        eye = pygame.Rect(cx + dx - 8, mask.centery - 5, 16, 10)
        pygame.draw.ellipse(surface, (240, 244, 255), eye)
        pygame.draw.circle(surface, (20, 20, 24),
                           (eye.centerx, eye.centery), 3)


def _paint_pulp_cover() -> pygame.Surface:
    w, h = 660, 990
    cover = pygame.Surface((w, h))
    cover.fill((226, 207, 163))
    rng = random.Random(78)

    # Paper grain, print specks and a worn spine.
    for _ in range(4200):
        x, y = rng.randrange(w), rng.randrange(h)
        shade = rng.randrange(95, 190)
        cover.set_at((x, y), (shade, shade - 18, shade - 36))
    pygame.draw.rect(cover, (28, 24, 30), (0, 0, w, h), 5)
    pygame.draw.rect(cover, (147, 54, 46), (14, 14, w - 28, h - 28), 2)
    spine = pygame.Surface((34, h), pygame.SRCALPHA)
    for x in range(34):
        alpha = int(85 * (1 - x / 34))
        pygame.draw.line(spine, (40, 24, 20, alpha), (x, 0), (x, h))
    cover.blit(spine, (0, 0))
    for x in (150, 506):
        pygame.draw.line(cover, (195, 172, 132), (x, 80), (x, 900), 1)

    tiny_font = pygame.font.SysFont("dejavuserif,serif", 15, bold=True)
    title_font = pygame.font.SysFont("dejavuserif,serif", 92, bold=True)
    sub_font = pygame.font.SysFont("dejavuserif,serif", 52, bold=True)
    tag_font = pygame.font.SysFont("dejavuserif,serif", 21, bold=True)
    pub_font = pygame.font.SysFont("dejavuserif,serif", 16, bold=True)

    top = tiny_font.render("A NOVEL OF THE FUTURE", True, (72, 55, 45))
    cover.blit(top, (w // 2 - top.get_width() // 2, 24))
    face = _outlined_text(title_font, "FACE", (244, 220, 160),
                          (41, 31, 34), 3)
    cover.blit(face, (w // 2 - face.get_width() // 2, 48))
    sub = _outlined_text(sub_font, "MASQUERADERS", (196, 64, 52),
                         (41, 31, 34), 2)
    cover.blit(sub, (w // 2 - sub.get_width() // 2, 154))

    art = pygame.Rect(36, 230, w - 72, 488)
    for y in range(art.height):
        t = y / max(1, art.height - 1)
        colour = (int(8 + 12 * t), int(20 + 28 * t), int(38 + 20 * t))
        pygame.draw.line(cover, colour,
                         (art.x, art.y + y), (art.right, art.y + y))
    for _ in range(120):
        x = rng.randrange(art.left, art.right)
        y = rng.randrange(art.top, art.bottom)
        shade = rng.randrange(120, 245)
        cover.set_at((x, y), (shade, shade, min(255, shade + 30)))
    planet = (art.centerx + 120, art.centery + 10)
    pygame.draw.circle(cover, (180, 76, 48), planet, 145)
    pygame.draw.circle(cover, (222, 122, 72), planet, 145, 5)
    pygame.draw.ellipse(cover, (236, 186, 112),
                        (planet[0] - 205, planet[1] - 58, 410, 116), 4)
    pygame.draw.ellipse(cover, (86, 150, 156),
                        (planet[0] - 185, planet[1] - 42, 370, 84), 2)
    pygame.draw.circle(cover, (120, 216, 206),
                       (planet[0] - 40, planet[1] - 48), 4)
    pygame.draw.circle(cover, (245, 224, 160),
                       (planet[0] + 70, planet[1] + 40), 3)

    _masked_face(cover, art.centerx - 135, art.centery + 100, 178, 2)
    _masked_face(cover, art.centerx + 2, art.centery + 38, 220, 4)
    _masked_face(cover, art.centerx + 150, art.centery + 118, 166, 5)

    # Halftone print texture over the painted panel.
    dots = pygame.Surface((art.w, art.h), pygame.SRCALPHA)
    for y in range(0, art.h, 5):
        for x in range(0, art.w, 5):
            pygame.draw.circle(dots, (20, 20, 30, 22), (x, y), 1)
    cover.blit(dots, art.topleft)
    pygame.draw.rect(cover, (240, 218, 172), art, 2)

    tag1 = tag_font.render("THEY CAME TO MASQUERADE.", True, (43, 35, 38))
    tag2 = tag_font.render("THEY STAYED TO INVADE.", True, (150, 50, 44))
    cover.blit(tag1, (w // 2 - tag1.get_width() // 2, 742))
    cover.blit(tag2, (w // 2 - tag2.get_width() // 2, 773))
    pygame.draw.line(cover, (147, 54, 46), (110, 830), (w - 110, 830), 2)
    pub = pub_font.render("NOVA PRESS", True, (43, 35, 38))
    cover.blit(pub, (58, 902))
    code = pub_font.render("X-148", True, (43, 35, 38))
    cover.blit(code, (w - code.get_width() - 58, 902))
    note = tiny_font.render("COMPLETE AND UNABRIDGED", True, (90, 68, 52))
    cover.blit(note, (w // 2 - note.get_width() // 2, 930))

    price = pygame.Surface((72, 72), pygame.SRCALPHA)
    pygame.draw.circle(price, (238, 216, 170), (36, 36), 30)
    pygame.draw.circle(price, (147, 54, 46), (36, 36), 30, 2)
    price_text = pub_font.render("35¢", True, (43, 35, 38))
    price.blit(price_text, (36 - price_text.get_width() // 2,
                            36 - price_text.get_height() // 2))
    cover.blit(price, (w - 92, 26))

    # A softly worn lower corner.
    for _ in range(24):
        x = rng.randrange(w - 130, w)
        y = rng.randrange(h - 30, h)
        cover.set_at((x, y), (200, 178, 140))
    return cover


_END_CARD_BASE: pygame.Surface | None = None


def _spaced_text(font: pygame.font.Font, text: str,
                 colour: tuple[int, int, int],
                 tracking: int = 6) -> pygame.Surface:
    glyphs = [font.render(ch, True, colour) for ch in text]
    width = sum(g.get_width() for g in glyphs) + tracking * max(0, len(glyphs) - 1)
    surface = pygame.Surface((width, font.get_height()), pygame.SRCALPHA)
    x = 0
    for glyph in glyphs:
        surface.blit(glyph, (x, 0))
        x += glyph.get_width() + tracking
    return surface


def _pulp_reference_earth() -> pygame.Surface | None:
    """Turn the reference Earth photo into a 1960s pulp-print backdrop."""
    reference = Path.home() / "Downloads" / "MovieTrailerTitleCard.jpg"
    if not reference.is_file():
        return None
    try:
        image = pygame.image.load(str(reference))
    except (pygame.error, OSError):
        return None
    if image.get_width() < 1100 or image.get_height() < 650:
        return None
    try:
        top = image.subsurface((0, 84, 300, 92)).copy()
        bottom = image.subsurface((0, 560, 300, 75)).copy()
    except ValueError:
        return None

    base = pygame.Surface((OUT_W, OUT_H))
    bottom_band = pygame.transform.smoothscale(bottom, (OUT_W, 540))
    base.blit(bottom_band, (0, 0))
    base.blit(pygame.transform.flip(bottom_band, False, True), (0, 540))
    top_band = pygame.transform.smoothscale(top, (OUT_W, 588))
    top_band.set_alpha(68)
    base.blit(pygame.transform.flip(top_band, True, True), (0, 210))
    base = pygame.transform.smoothscale(
        pygame.transform.smoothscale(base, (480, 270)), (OUT_W, OUT_H))

    arr = pygame.surfarray.array3d(base).astype(np.float32)
    lum = (arr[:, :, 0] * 0.299 + arr[:, :, 1] * 0.587
           + arr[:, :, 2] * 0.114) / 255.0
    lum = np.clip((lum - 0.08) * 1.32, 0.0, 1.0)
    rng = np.random.default_rng(1968)
    lum = np.clip(lum + rng.normal(0.0, 0.035, lum.shape), 0.0, 1.0)
    thresholds = (0.10, 0.22, 0.34, 0.46, 0.58, 0.72, 0.86)
    palette = (
        (10, 18, 30), (21, 47, 52), (34, 69, 64),
        (62, 87, 63), (103, 107, 70), (166, 153, 108),
        (224, 209, 164),
    )
    index = np.digitize(lum, thresholds)
    out = np.zeros_like(arr)
    for i, colour in enumerate(palette):
        out[index == i] = colour

    # Warm sun-side ink and a burnt-orange glow on the right.
    xx = np.linspace(0.0, 1.0, OUT_W)[:, None]
    out[:, :, 0] += xx * 12
    out[:, :, 2] -= xx * 10
    grid_x, grid_y = np.ogrid[:OUT_W, :OUT_H]
    distance = np.sqrt((grid_x - 1510) ** 2 + (grid_y - 260) ** 2)
    glow = np.clip(1.0 - distance / 560.0, 0.0, 1.0) ** 2
    out[:, :, 0] += glow * 90
    out[:, :, 1] += glow * 45
    out[:, :, 2] += glow * 12
    out = np.clip(out, 0, 255).astype(np.uint8)
    surface = pygame.Surface((OUT_W, OUT_H))
    pygame.surfarray.blit_array(surface, out)

    # Halftone dots and paper grain.
    dots = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    for y in range(0, OUT_H, 6):
        offset = 3 if (y // 6) % 2 else 0
        for x in range(0, OUT_W, 6):
            pygame.draw.circle(dots, (22, 20, 24, 18), (x + offset, y), 1)
    surface.blit(dots, (0, 0))
    grain = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    rng = random.Random(1968)
    for _ in range(2600):
        x = rng.randrange(OUT_W)
        y = rng.randrange(OUT_H)
        value = rng.randrange(70, 240)
        grain.set_at((x, y), (value, value, value, 18))
    surface.blit(grain, (0, 0))

    vignette = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    for inset in range(110):
        alpha = int(1.3 * (110 - inset))
        pygame.draw.rect(vignette, (0, 0, 0, alpha),
                         (inset, inset, OUT_W - inset * 2,
                          OUT_H - inset * 2), 1)
    surface.blit(vignette, (0, 0))
    return surface


def _earth_background() -> pygame.Surface:
    # The end card uses one of the game's own painted paperback covers,
    # cropped above the baked-in book title.
    try:
        from deps import covers as cover_painter
    except Exception:  # noqa: BLE001 - fall back to the procedural sky
        cover_painter = None
    if cover_painter is not None:
        cover = cover_painter.make_cover(
            random.Random(6), OUT_W, OUT_H).copy()
        cover.set_alpha(255)
        crop = cover.subsurface((284, 0, 1352, 760)).copy()
        bg = pygame.transform.smoothscale(crop, (OUT_W, OUT_H))
        grade = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
        for y in range(OUT_H):
            t = y / max(1, OUT_H - 1)
            alpha = int(34 + 48 * t)
            pygame.draw.line(grade, (4, 6, 12, alpha), (0, y),
                             (OUT_W, y))
        bg.blit(grade, (0, 0))
        vignette = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
        for inset in range(100):
            alpha = int(1.1 * (100 - inset))
            pygame.draw.rect(vignette, (0, 0, 0, alpha),
                             (inset, inset, OUT_W - inset * 2,
                              OUT_H - inset * 2), 1)
        bg.blit(vignette, (0, 0))
        return bg
    reference = _pulp_reference_earth()
    if reference is not None:
        return reference
    rng = random.Random(417)
    low = pygame.Surface((480, 270))
    for y in range(270):
        t = y / 269
        colour = (int(7 + 8 * t), int(22 + 18 * t), int(31 + 10 * t))
        pygame.draw.line(low, colour, (0, y), (480, y))
    for _ in range(110):
        x = rng.randrange(-80, 540)
        y = rng.randrange(-40, 300)
        w = rng.randrange(30, 180)
        h = rng.randrange(16, 95)
        colour = rng.choice((
            (39, 58, 43), (55, 68, 44), (72, 72, 45),
            (31, 50, 47), (86, 79, 49), (24, 42, 43)))
        pygame.draw.ellipse(low, colour, (x, y, w, h))
    clouds = pygame.Surface((480, 270), pygame.SRCALPHA)
    for _ in range(180):
        x = rng.randrange(-50, 520)
        y = rng.randrange(-30, 280)
        w = rng.randrange(20, 130)
        h = rng.randrange(4, 24)
        pygame.draw.ellipse(
            clouds, (210, 220, 214, rng.randrange(12, 55)),
            (x, y, w, h))
    low.blit(clouds, (0, 0))
    bg = pygame.Surface((OUT_W, OUT_H))
    pygame.transform.smoothscale(low, (OUT_W, OUT_H), bg)

    # Fine cloud wisps and coastal detail over the soft base texture.
    detail = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    for _ in range(420):
        x = rng.randrange(-100, OUT_W + 100)
        y = rng.randrange(-60, OUT_H + 60)
        w = rng.randrange(30, 260)
        h = rng.randrange(3, 18)
        colour = rng.choice((
            (225, 232, 228, rng.randrange(8, 26)),
            (180, 205, 200, rng.randrange(6, 20)),
            (22, 48, 50, rng.randrange(8, 22)),
        ))
        pygame.draw.ellipse(detail, colour, (x, y, w, h))
    for _ in range(90):
        x = rng.randrange(0, OUT_W)
        y = rng.randrange(0, OUT_H)
        length = rng.randrange(50, 240)
        pygame.draw.line(
            detail, (235, 240, 235, rng.randrange(8, 22)),
            (x, y), (x + length, y + rng.randrange(-18, 19)), 1)
    bg.blit(detail, (0, 0))

    haze = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    for y in range(190):
        alpha = int(24 * (1 - y / 190))
        pygame.draw.line(haze, (56, 112, 132, alpha),
                         (0, y), (OUT_W, y))
    for y in range(160):
        alpha = int(18 * (y / 160))
        pygame.draw.line(haze, (30, 70, 84, alpha),
                         (0, OUT_H - 1 - y), (OUT_W, OUT_H - 1 - y))
    bg.blit(haze, (0, 0))

    grade = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    for y in range(OUT_H):
        t = y / max(1, OUT_H - 1)
        alpha = int(48 + 90 * abs(t - 0.45))
        pygame.draw.line(grade, (2, 8, 14, alpha), (0, y), (OUT_W, y))
    bg.blit(grade, (0, 0))

    flare = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    colours = (
        (255, 90, 90, 45), (255, 160, 90, 45),
        (255, 235, 130, 42), (130, 245, 170, 36),
        (100, 170, 255, 38),
    )
    for i, colour in enumerate(colours):
        pygame.draw.line(flare, colour, (1300, 236 + i * 5),
                         (1630, 254 + i * 5), 2)
    for radius, alpha in ((80, 12), (52, 20), (30, 34), (12, 70)):
        pygame.draw.circle(flare, (255, 255, 255, alpha),
                           (1512, 262), radius)
    for cx, cy, radius, alpha in ((1320, 340, 12, 18),
                                  (1660, 200, 18, 12)):
        pygame.draw.circle(flare, (255, 230, 200, alpha),
                           (cx, cy), radius, 2)
    bg.blit(flare, (0, 0))

    vignette = pygame.Surface((OUT_W, OUT_H), pygame.SRCALPHA)
    for inset in range(110):
        alpha = int(1.3 * (110 - inset))
        pygame.draw.rect(vignette, (0, 0, 0, alpha),
                         (inset, inset, OUT_W - inset * 2,
                          OUT_H - inset * 2), 1)
    bg.blit(vignette, (0, 0))
    return bg


def _laurel(surface: pygame.Surface, cx: int, cy: int,
            award: str, festival: str) -> None:
    white = (236, 239, 244)
    left = ((cx - 44, cy - 42), (cx - 55, cy - 18),
            (cx - 53, cy + 12), (cx - 38, cy + 40))
    right = tuple((2 * cx - x, y) for x, y in left)
    pygame.draw.lines(surface, white, False, left, 2)
    pygame.draw.lines(surface, white, False, right, 2)
    for side in (-1, 1):
        for step in range(8):
            y = cy - 34 + step * 9
            if side < 0:
                x = cx - 49 + step * 2
            else:
                x = cx + 49 - step * 2
            pygame.draw.ellipse(surface, white, (x - 3, y - 1, 6, 3), 1)
    small = pygame.font.SysFont("dejavusanscondensed,sans", 10, bold=True)
    tiny = pygame.font.SysFont("dejavusanscondensed,sans", 9)
    a = small.render(award, True, white)
    f = tiny.render(festival, True, white)
    surface.blit(a, (cx - a.get_width() // 2, cy - 9))
    surface.blit(f, (cx - f.get_width() // 2, cy + 6))


def _draw_badge(surface: pygame.Surface, text: str, cx: int, y: int,
                font: pygame.font.Font) -> None:
    label = font.render(text, True, (15, 15, 17))
    w = label.get_width() + 28
    rect = pygame.Rect(cx - w // 2, y, w, 42)
    pygame.draw.rect(surface, (245, 245, 245), rect, border_radius=8)
    surface.blit(label, (rect.centerx - label.get_width() // 2,
                         rect.centery - label.get_height() // 2))


def _build_end_card() -> pygame.Surface:
    card = _earth_background()
    sans = pygame.font.SysFont("dejavusanscondensed,sans", 24, bold=True)
    spaced_font = pygame.font.SysFont(
        "dejavusanscondensed,sans", 24, bold=True)
    face_font = pygame.font.SysFont("dejavusans", 210, bold=True)
    masq_font = pygame.font.SysFont("dejavusans", 108, bold=True)
    billing = pygame.font.SysFont(
        "dejavusanscondensed,sans", 26, bold=True)
    billing_small = pygame.font.SysFont(
        "dejavusanscondensed,sans", 23)

    # Software-style badges, but for this game.
    left = "ARCADE"
    year = "1978"
    right = "PULP"
    width = (sans.size(left)[0] + 28 + sans.size(year)[0] + 34
             + sans.size(right)[0] + 28)
    x = OUT_W // 2 - width // 2
    _draw_badge(card, left, x + (sans.size(left)[0] + 28) // 2, 112, sans)
    x += sans.size(left)[0] + 28
    year_label = sans.render(year, True, (250, 250, 250))
    card.blit(year_label, (x + 17, 119))
    x += sans.size(year)[0] + 34
    _draw_badge(card, right, x + (sans.size(right)[0] + 28) // 2,
                112, sans)

    intro = _spaced_text(
        spaced_font, "A NEW ARCADE SAGA", (250, 250, 250), 7)
    card.blit(intro, (OUT_W // 2 - intro.get_width() // 2, 202))

    orange = (248, 61, 14)
    face = face_font.render("FACE", True, orange)
    shadow = face_font.render("FACE", True, (18, 9, 8))
    fy = 252
    card.blit(shadow, (OUT_W // 2 - face.get_width() // 2 + 6, fy + 6))
    card.blit(face, (OUT_W // 2 - face.get_width() // 2, fy))
    masq = masq_font.render("MASQUERADERS", True, orange)
    mshadow = masq_font.render("MASQUERADERS", True, (18, 9, 8))
    my = fy + face.get_height() - 22
    card.blit(mshadow, (OUT_W // 2 - masq.get_width() // 2 + 4, my + 4))
    card.blit(masq, (OUT_W // 2 - masq.get_width() // 2, my))

    laurels = (
        ("WINNER", "ARCADE FESTIVAL"),
        ("OFFICIAL", "PULP ARCADE"),
        ("BEST", "RETRO SHOOTER"),
    )
    for i, (award, festival) in enumerate(laurels):
        y = 250 + i * 170
        _laurel(card, 138, y, award, festival)
        _laurel(card, OUT_W - 138, y, award, festival)

    lines = (
        ("BADABADABOOM PRESENTS   A   PROCEDURAL CHAOS   FILM", billing),
        ("STARRING  THE LAST PILOT   THE SQUID   THE CRAB & THE OCTOPUS   THE ROAMERS   THE CAPITAL SHIPS", billing_small),
        ("MUSIC BY THE SYNTH ENGINE   COVER ART BY 1960s PULP   DIRECTED BY PROCEDURAL CHAOS", billing_small),
        ("PLAY FREE ON GITHUB   ·   github.com/BadaBadaBoom/space_invaders   ·   WINDOWS / macOS / LINUX", billing),
    )
    y = 780
    for text, font in lines:
        label = font.render(text, True, (238, 239, 243))
        card.blit(label, (OUT_W // 2 - label.get_width() // 2, y))
        y += 40

    # Widescreen letterbox.
    pygame.draw.rect(card, (0, 0, 0), (0, 0, OUT_W, 64))
    pygame.draw.rect(card, (0, 0, 0), (0, OUT_H - 64, OUT_W, 64))
    return card


def draw_end_card(frame: pygame.Surface, t: float) -> None:
    """Letterboxed movie-trailer title card in the reference layout."""
    global _END_CARD_BASE
    if _END_CARD_BASE is None:
        _END_CARD_BASE = _build_end_card()
    frame.blit(_END_CARD_BASE, (0, 0))
    rng = random.Random(9000 + int(t * 30))
    for _ in range(220):
        x = rng.randrange(OUT_W)
        y = rng.randrange(64, OUT_H - 64)
        shade = rng.randrange(110, 240)
        frame.set_at((x, y), (shade, shade, shade))


_END_SPRITES: list[pygame.Surface] = []


def prepare_end_sprites(game: Game) -> None:
    del _END_SPRITES[:]
    for row in (0, 1, 3):
        sprite = game.classic_invader_sprite(row, 0)
        _END_SPRITES.append(pygame.transform.scale(
            sprite, (sprite.get_width() * 3, sprite.get_height() * 3)))
    del _PULP_FACES[:]
    _PULP_FACES.extend(tile for tile, _palette in load_avatar_tiles(size=190))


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
