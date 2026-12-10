"""Repeatable render-path FPS check for the title, playfield and overlays.

Examples:
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
        .venv/bin/python tools/fps_check.py --headless

    SDL_AUDIODRIVER=dummy prime-run \
        .venv/bin/python tools/fps_check.py
"""
from __future__ import annotations

import argparse
import os
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--headless", action="store_true")
parser.add_argument("--frames", type=int, default=120)
parser.add_argument("--uncapped", action="store_true")
args = parser.parse_args()

if args.headless:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

pygame.init()
screen = (pygame.display.set_mode((800, 600)) if args.headless
          else pygame.display.set_mode((0, 0), pygame.FULLSCREEN))
pygame.display.set_caption("Space Invaders - FPS check")

from crt import CrtOverlay  # noqa: E402
from game import Game  # noqa: E402
from leaderboard import Leaderboard  # noqa: E402

clock = pygame.time.Clock()
game = Game(seed=3,
            leaderboard=Leaderboard(pathlib.Path(tempfile.mkdtemp()) / "s.json"))
crt = CrtOverlay((800, 600), preset="medium", intensity=1.0)


def set_state(name: str) -> None:
    if name == "title":
        game.state = "title"
        return
    if name == "wave1":
        game.start()
        game.state = "playing"
        game.wave_intro_time = 0.0
        return
    if name == "boss":
        game.start()
        game.wave = 5
        game.spawn_wave()
        game.update_boss(1.0)
        game.wave_intro_time = 0.0
        game.state = "playing"
        return
    if name == "help":
        game.state = "help"
        game.help_page = 0
        return
    if name == "profile":
        game.state = "help"
        game.help_page = 5
        return
    if name == "scores":
        game.state = "scores"
        game.scores_board = "standard"
        game.scores_daily_key = None
        return
    if name == "settings":
        game.state = "settings"
        game.settings_index = 0
        return
    raise SystemExit(f"unknown state {name}")


def measure(name: str) -> None:
    set_state(name)
    for _ in range(8):          # warm caches
        game.draw(game.canvas)
        crt.apply_inplace(game.canvas, t=time.perf_counter())
        game.present(screen)
        pygame.display.flip()
        clock.tick(60)
    start = time.perf_counter()
    for _ in range(args.frames):
        game.draw(game.canvas)
        crt.apply_inplace(game.canvas, t=time.perf_counter())
        game.present(screen)
        pygame.display.flip()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                raise SystemExit
        if not args.uncapped:
            clock.tick(60)
    elapsed = time.perf_counter() - start
    print(f"{name:9s} {args.frames / elapsed:6.1f} fps  "
          f"{1000 * elapsed / args.frames:5.2f} ms/frame", flush=True)


for state in ("title", "wave1", "boss", "help", "profile", "scores",
              "settings"):
    measure(state)
game.shutdown()
pygame.quit()
