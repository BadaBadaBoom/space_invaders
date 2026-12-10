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
    ALIEN_H,
    ALIEN_W,
    BOSS_H,
    BOSS_W,
    BOSS_Y,
    FIELD_TOP,
    FLOOR_Y,
    HEIGHT,
    LEFT_WALL,
    PLAYER_BULLET_SPEED,
    PLAYER_H,
    PLAYER_W,
    RIGHT_WALL,
    UFO_H,
    UFO_W,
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
    game.lives = 3
    game.combo = 7
    game.combo_time = 1.2
    game.best_chain = 7
    game.wave_best_chain = 7
    game.player.x = WIDTH / 2 - PLAYER_W / 2
    game.player.rapid = 6.0
    game.player.triple = 8.0
    game.player.muzzle = 0.03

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

    for index in (5, 14, 23):
        alien = game.aliens[index]
        alien.alive = False
        game.spawn_debris(alien)
    game.spawn_sparks(260, 250)
    game.spawn_sparks(520, 210)
    game.spawn_popup(300, 230, "+120", (255, 220, 120))

    game.player_bullets = [
        Bullet(310, 470, -PLAYER_BULLET_SPEED, True),
        Bullet(494, 420, -PLAYER_BULLET_SPEED, True),
    ]
    game.alien_bullets = [
        Bullet(210, 360, ALIEN_BULLET_SPEED, False),
        Bullet(430, 300, ALIEN_BULLET_SPEED, False),
        Bullet(610, 390, ALIEN_BULLET_SPEED, False),
    ]
    game.powerups = [
        PowerUp("rapid", 330, 300),
        PowerUp("triple", 470, 245),
        PowerUp("repair", 600, 340),
    ]
    if game.avatar_tiles:
        for index, (x, y, vx, vy) in enumerate((
                (180, 410, 90, -55), (620, 300, -80, 60))):
            image, palette = game.avatar_tiles[index % len(game.avatar_tiles)]
            game.drifters.append(Drifter(image, palette, x, y, vx, vy))
    game.ufo = Ufo(x=380, y=UFO_Y, vx=90, points=300)
    return game


def stage_classic(board: Leaderboard) -> Game:
    game = new_game(22, "classic", board, "classic")
    game.wave = 4
    game.spawn_wave()
    game.wave_intro_time = 0.0
    game.score = 12480
    game.lives = 3
    game.player.x = WIDTH / 2 - PLAYER_W / 2
    game.player.muzzle = 0.03
    game.player_bullets = [
        Bullet(300, 470, -PLAYER_BULLET_SPEED, True),
        Bullet(500, 430, -PLAYER_BULLET_SPEED, True),
    ]
    game.alien_bullets = [
        Bullet(240, 330, ALIEN_BULLET_SPEED, False),
        Bullet(560, 370, ALIEN_BULLET_SPEED, False),
    ]
    game.ufo = Ufo(x=480, y=UFO_Y, vx=-78, points=300)
    for index, shield in enumerate(game.shields):
        if index % 2 == 0:
            shield.damage(12, 7 + index, radius=1.7)
        else:
            shield.damage(9, 14 - index, radius=1.4)
    for index in (7, 19):
        alien = game.aliens[index]
        alien.alive = False
        game.spawn_debris(alien)
    return game


def stage_boss(board: Leaderboard) -> Game:
    game = new_game(23, "standard", board, "solar")
    game.wave = 15
    game.spawn_wave()
    game.wave_intro_time = 0.0
    game.boss_entry = 0.0
    game.boss.y = BOSS_Y
    game.score = 48620
    game.lives = 3
    game.combo = 8
    game.combo_time = 1.4
    game.best_chain = 8
    game.player.x = WIDTH / 2 - PLAYER_W / 2
    game.player.rapid = 6.0
    game.player.triple = 8.0
    game.player.muzzle = 0.03
    game.boss.hp = max(1, int(game.boss.max_hp * 0.55))
    for index, module in enumerate(game.boss.modules):
        if index % 3 == 0:
            module.hp = max(1, module.hp // 3)
    game.player_bullets = [
        Bullet(290, 450, -PLAYER_BULLET_SPEED, True),
        Bullet(400, 400, -PLAYER_BULLET_SPEED, True),
        Bullet(535, 470, -PLAYER_BULLET_SPEED, True),
    ]
    for i in range(7):
        game.alien_bullets.append(Bullet(
            game.boss.x + 22 + i * 14, game.boss.y + BOSS_H + 16,
            ALIEN_BULLET_SPEED * 1.3, False, kind="boss"))
    game.alien_bullets.append(Bullet(
        game.boss.x + BOSS_W / 2, game.boss.y + BOSS_H - 4,
        ALIEN_BULLET_SPEED * 1.1, False, kind="heavy"))
    game.mines = [Mine(240, 450), Mine(590, 500)]
    game.spawn_sparks(game.boss.x + BOSS_W / 2, game.boss.y + BOSS_H / 2)
    return game


def stage_title(board: Leaderboard) -> Game:
    game = Game(seed=24, mode="standard", leaderboard=board,
                settings=dict(SETTINGS))
    game.state = "title"
    game.shutdown()
    game.cover_prefetcher = None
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


def update_standard(game: Game, dt: float, t: float) -> None:
    game.alien_anim += dt * 4.2
    game.player.x = WIDTH / 2 - PLAYER_W / 2 + math.sin(t * 1.55) * 125
    game.player.move_dir = 1 if math.cos(t * 1.55) >= 0 else -1
    game.player.muzzle = 0.02 if int(t * 8) % 3 else 0.0
    game.combo_time = max(0.55, game.combo_time - dt * 0.08)
    game.update_drifters(dt)
    game.drifter_timer = 99.0
    if game.ufo is not None:
        game.ufo.x += game.ufo.vx * dt
        if game.ufo.x > WIDTH + 10:
            game.ufo.x = -UFO_W
        elif game.ufo.x + UFO_W < -10:
            game.ufo.x = WIDTH
    for powerup in game.powerups:
        powerup.y += 24.0 * dt
        if powerup.y > FLOOR_Y:
            powerup.y = FIELD_TOP + 100
    tick_bullets(game, dt, player_rate=0.34, alien_rate=0.55)
    game.update_effects(dt)
    game.update_feedback(dt)


def update_classic(game: Game, dt: float, t: float) -> None:
    game.alien_anim += dt * 4.0
    game.player.x = WIDTH / 2 - PLAYER_W / 2 + math.sin(t * 1.7) * 135
    game.player.move_dir = 1 if math.cos(t * 1.7) >= 0 else -1
    game.player.muzzle = 0.02 if int(t * 8) % 3 else 0.0
    if game.ufo is not None:
        game.ufo.x += game.ufo.vx * dt
        if game.ufo.x + UFO_W < -10:
            game.ufo.x = WIDTH
        elif game.ufo.x > WIDTH + 10:
            game.ufo.x = -UFO_W
    tick_bullets(game, dt, player_rate=0.42, alien_rate=0.8)
    game.update_effects(dt)
    game.update_feedback(dt)


def update_boss(game: Game, dt: float, t: float) -> None:
    boss = game.boss
    boss.x = (WIDTH - BOSS_W) / 2 + math.sin(t * 0.9) * 30
    boss.y = BOSS_Y + math.sin(t * 1.6) * 4
    game.player.x = WIDTH / 2 - PLAYER_W / 2 + math.sin(t * 1.4) * 110
    game.player.move_dir = 1 if math.cos(t * 1.4) >= 0 else -1
    game.player.muzzle = 0.02 if int(t * 9) % 3 else 0.0
    game.combo_time = max(0.65, game.combo_time - dt * 0.05)
    tick_bullets(game, dt, player_rate=0.24, alien_rate=0.35)
    for mine in game.mines:
        mine.y += 20.0 * dt
        if mine.y > FLOOR_Y:
            mine.y = FIELD_TOP + 240
    game.update_effects(dt)
    game.update_feedback(dt)


def tick_bullets(game: Game, dt: float, player_rate: float,
                 alien_rate: float) -> None:
    player_bullets = []
    for bullet in game.player_bullets:
        bullet.y += bullet.vy * dt
        if bullet.y > FIELD_TOP - 20:
            player_bullets.append(bullet)
    game.player_bullets = player_bullets
    alien_bullets = []
    for bullet in game.alien_bullets:
        bullet.y += bullet.vy * dt
        if bullet.y < FLOOR_Y + 20:
            alien_bullets.append(bullet)
    game.alien_bullets = alien_bullets
    # The caller's local time is not passed here; use per-game accumulators
    # to decide when to add fresh shots.
    game._trailer_player_accum = getattr(
        game, "_trailer_player_accum", 0.0) + dt
    game._trailer_alien_accum = getattr(
        game, "_trailer_alien_accum", 0.0) + dt
    if game._trailer_player_accum >= player_rate:
        game._trailer_player_accum = 0.0
        x = game.player.x + PLAYER_W / 2 - 2
        game.player_bullets.append(
            Bullet(x, game.player.y - 8, -PLAYER_BULLET_SPEED, True))
    if game._trailer_alien_accum >= alien_rate:
        game._trailer_alien_accum = 0.0
        x = LEFT_WALL + 30 + game.rng.random() * (RIGHT_WALL - LEFT_WALL - 70)
        game.alien_bullets.append(
            Bullet(x, FIELD_TOP + 190, ALIEN_BULLET_SPEED, False))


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


def draw_end_card(frame: pygame.Surface, t: float) -> None:
    frame.fill((5, 8, 20))
    star = random.Random(6)
    for _ in range(180):
        x = star.randrange(OUT_W)
        y = star.randrange(OUT_H)
        shade = star.randrange(45, 190)
        pygame.draw.rect(frame, (shade, shade, min(255, shade + 30)),
                         (x, y, 1 + (shade > 130), 1 + (shade > 150)))
    glow = pygame.Surface((OUT_W, 300), pygame.SRCALPHA)
    for y in range(300):
        alpha = int(34 * (1 - abs(y - 150) / 150))
        pygame.draw.line(glow, (20, 80, 100, alpha), (0, y), (OUT_W, y))
    frame.blit(glow, (0, OUT_H // 2 - 260))
    title_font = pygame.font.SysFont(
        "dejavusansmono,monospace", 92, bold=True)
    sub_font = pygame.font.SysFont(
        "dejavusansmono,monospace", 34, bold=True)
    url_font = pygame.font.SysFont("dejavusansmono,monospace", 25)
    tiny_font = pygame.font.SysFont("dejavusansmono,monospace", 18)
    title = title_font.render("SPACE INVADERS", True, (255, 242, 202))
    sub = sub_font.render("PLAY FREE ON GITHUB", True, (255, 218, 120))
    url = url_font.render("github.com/BadaBadaBoom/space_invaders",
                          True, (150, 225, 255))
    plate = tiny_font.render("WINDOWS  ·  macOS  ·  LINUX  ·  NO PYTHON REQUIRED",
                             True, (160, 170, 210))
    frame.blit(title, (OUT_W // 2 - title.get_width() // 2, 350))
    pygame.draw.line(frame, (255, 218, 120), (520, 470), (1400, 470), 2)
    frame.blit(sub, (OUT_W // 2 - sub.get_width() // 2, 500))
    frame.blit(url, (OUT_W // 2 - url.get_width() // 2, 580))
    frame.blit(plate, (OUT_W // 2 - plate.get_width() // 2, 650))
    # A few classic invaders as a footer motif.
    if _END_SPRITES:
        for index, sprite in enumerate(_END_SPRITES):
            x = OUT_W // 2 - 250 + index * 170
            frame.blit(sprite, (x, 735))
        sig = caption_font().render(
            "30 SECOND TRAILER", True, (95, 105, 150))
        frame.blit(sig, (OUT_W // 2 - sig.get_width() // 2, 850))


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
    pygame.display.set_caption("Space Invaders — Trailer")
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
                title.state = "title"
                draw_game(title, frame, elapsed, crt, "SPACE INVADERS",
                          (255, 220, 120), with_crt=True)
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
             f"afade=t=in:st=0:d=0.6,"
             f"afade=t=out:st={fade_out:.2f}:d=1.8,"
             "volume=0.85[a]"),
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart", str(output),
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
