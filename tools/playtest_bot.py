"""Invincible live/headless soak and play-test bot.

Examples
--------
Headless 10-wave soak:
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
        .venv/bin/python tools/playtest_bot.py --headless --waves 10

Live on the current display:
    SDL_AUDIODRIVER=dummy prime-run .venv/bin/python tools/playtest_bot.py

The bot is intentionally simple: it stays alive with invincibility, prioritises
firing lanes that are clear of bunkers, and drills a lane when every available
target is blocked. It is a regression/soak tool, not a skilled player.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--headless", action="store_true",
                    help="run without a window")
parser.add_argument("--live", action="store_true",
                    help="force a fullscreen window (default when not headless)")
parser.add_argument("--waves", type=int, default=10,
                    help="number of waves to clear (default 10)")
parser.add_argument("--spray", action="store_true",
                    help="fire while moving instead of only when lined up")
parser.add_argument("--seed", type=int, default=10010,
                    help="game seed (default 10010)")
parser.add_argument("--out", type=pathlib.Path,
                    default=pathlib.Path(tempfile.gettempdir())
                    / "space_invaders_playtest",
                    help="screenshot/result output directory")
args = parser.parse_args()

HEADLESS = args.headless
if HEADLESS:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

pygame.init()
if HEADLESS:
    screen = pygame.display.set_mode((800, 600))
else:
    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.display.set_caption("Space Invaders - play test")

from config import ALIEN_W, BOSS_W  # noqa: E402
from game import Game  # noqa: E402
from leaderboard import Leaderboard  # noqa: E402

OUT = args.out.expanduser().resolve()
OUT.mkdir(parents=True, exist_ok=True)
DT = 1.0 / 60.0
TARGET_WAVE = max(2, args.waves + 1)
SIM_LIMIT = 900.0
clock = pygame.time.Clock()


def lane_clear(game: Game, x: float) -> bool:
    """True when a 4 px player bolt can pass the bunkers at x."""
    if not getattr(game, "shields_active", True):
        return True
    for shield in game.shields:
        if x < shield.x - 3 or x > shield.x + shield.width + 3:
            continue
        c0 = int((x - 3 - shield.x) // shield.cell)
        c1 = int((x + 3 - shield.x) // shield.cell)
        c0 = max(0, min(shield.cols - 1, c0))
        c1 = max(0, min(shield.cols - 1, c1))
        for row in range(shield.rows):
            for col in range(c0, c1 + 1):
                if shield.cells[row][col]:
                    return False
    return True


def choose_target(game: Game) -> tuple[float | None, bool]:
    """Return (target player-centre x, lane_is_clear)."""
    boss = game.boss
    if boss is not None:
        centre = boss.x + BOSS_W / 2
        choices = [centre]
        choices += [m.rect_at(boss).centerx for m in boss.modules if m.alive]
        for i in range(9):
            choices.append(boss.x + 10 + i * (BOSS_W - 20) / 8)
        clear = [x for x in choices if lane_clear(game, x)]
        if clear:
            return min(clear, key=lambda x: abs(x - centre)), True
        return centre, False

    candidates = [a for a in game.aliens if a.alive and not a.diving]
    if not candidates:
        return None, False
    clear = [a for a in candidates
             if lane_clear(game, a.x + ALIEN_W / 2)]
    pool = clear or candidates
    target = max(pool, key=lambda a: a.y)
    return target.x + ALIEN_W / 2, bool(clear)


def drive(game: Game) -> tuple[int, bool]:
    """One frame of bot input: move under the target, fire when lined up."""
    if game.state != "playing" or game.wave_intro_time > 0:
        return 0, False
    target, _clear = choose_target(game)
    if target is None:
        return 0, False
    diff = target - game.player.center_x
    move = 0 if abs(diff) < 4 else (1 if diff > 0 else -1)
    entry_locked = game.boss is not None and game.boss_entry > 0
    aligned = abs(diff) <= 8
    if args.spray:
        fire = not entry_locked
    else:
        fire = (not entry_locked) and (aligned or game.wave_elapsed > 35.0)
    return move, fire


def summary(game: Game, elapsed: float) -> dict:
    stats = game.run_stats()
    return {
        "waves_cleared": max(0, game.wave - 1),
        "wave": game.wave,
        "score": game.score,
        "lives": game.lives,
        "invincible": game.invincible,
        "accuracy": stats["accuracy"],
        "bunker": stats["bunker"],
        "best_chain": game.best_chain,
        "medals": {
            "gold": game.gold_medals,
            "silver": game.silver_medals,
            "bronze": game.bronze_medals,
        },
        "grade": game.run_grade(),
        "shots_fired": game.shots_fired,
        "shots_hit": game.shots_hit,
        "sim_seconds": round(elapsed, 2),
    }


def draw_summary(game: Game, result: dict) -> None:
    game.draw(game.canvas)
    game.present(screen)
    sw, sh = screen.get_size()
    shade = pygame.Surface((sw, sh), pygame.SRCALPHA)
    shade.fill((4, 6, 18, 205))
    screen.blit(shade, (0, 0))
    font_big = pygame.font.SysFont("dejavusansmono", 40, bold=True)
    font = pygame.font.SysFont("dejavusansmono", 22)
    lines = (
        ("PLAY TEST COMPLETE", (255, 220, 120)),
        (f"{result['waves_cleared']} WAVES CLEARED", (255, 255, 255)),
        (f"SCORE {result['score']}    GRADE {result['grade']}",
         (220, 230, 255)),
        (f"ACC {result['accuracy']:.1f}%    "
         f"BUNKER {result['bunker']:.1f}%", (180, 195, 230)),
        (f"BEST CHAIN ×{result['best_chain']}    "
         f"MEDALS G{result['medals']['gold']} "
         f"S{result['medals']['silver']} "
         f"B{result['medals']['bronze']}", (180, 195, 230)),
        (f"LIVES {result['lives']}    INVINCIBLE", (255, 140, 160)),
    )
    y = sh // 2 - 120
    for text, colour in lines:
        label = (font_big.render(text, True, colour)
                 if text == "PLAY TEST COMPLETE"
                 else font.render(text, True, colour))
        screen.blit(label, ((sw - label.get_width()) // 2, y))
        y += label.get_height() + 12
    pygame.display.flip()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="si_playtest_") as tmp:
        game = Game(seed=args.seed,
                    leaderboard=Leaderboard(pathlib.Path(tmp) / "scores.json"))
        try:
            game.start()
            game.invincible = True
            wave_start_sim = 0.0
            sim_time = 0.0
            wall_start = time.perf_counter()
            last_wave = game.wave
            saved: set[int] = set()
            wave_log: list[dict] = []
            print(f"playtest start: wave {game.wave}, "
                  f"invincible={game.invincible}", flush=True)

            while game.wave < TARGET_WAVE and sim_time < SIM_LIMIT:
                move, fire = drive(game)
                game.update(DT, move, fire)
                game.update_effects(DT)
                game.update_feedback(DT)
                sim_time += DT
                if not HEADLESS:
                    game.draw(game.canvas)
                    game.present(screen)
                    pygame.display.flip()
                    for event in pygame.event.get():
                        if event.type == pygame.QUIT:
                            return 1
                        if (event.type == pygame.KEYDOWN
                                and event.key == pygame.K_ESCAPE):
                            return 1
                    if game.wave not in saved and game.wave_intro_time > 0:
                        saved.add(game.wave)
                        pygame.image.save(
                            screen, OUT / f"wave{game.wave:02d}_screen.png")
                        pygame.image.save(
                            game.canvas, OUT / f"wave{game.wave:02d}.png")
                    clock.tick(60)
                if game.wave != last_wave:
                    wave_log.append({
                        "wave_cleared": last_wave,
                        "new_wave": game.wave,
                        "score": game.score,
                        "medal": game.last_wave_medal,
                        "seconds": round(sim_time - wave_start_sim, 2),
                    })
                    print(f"wave {last_wave} cleared in "
                          f"{wave_log[-1]['seconds']}s, score {game.score}, "
                          f"medal {game.last_wave_medal or '-'}", flush=True)
                    last_wave = game.wave
                    wave_start_sim = sim_time

            result = summary(game, sim_time)
            result["wave_log"] = wave_log
            result["stalled"] = game.wave < TARGET_WAVE
            result["wall_seconds"] = round(time.perf_counter() - wall_start, 2)
            (OUT / "result.json").write_text(
                json.dumps(result, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(result, indent=2), flush=True)

            if HEADLESS:
                return 0 if not result["stalled"] else 1

            # Join the cover painter before drawing the summary / quitting.
            game.shutdown()
            draw_summary(game, result)
            pygame.image.save(screen, OUT / "summary_screen.png")
            end = time.perf_counter() + 8.0
            while time.perf_counter() < end:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        end = 0
                    if (event.type == pygame.KEYDOWN
                            and event.key == pygame.K_ESCAPE):
                        end = 0
                clock.tick(30)
            return 0 if not result["stalled"] else 1
        finally:
            game.shutdown()
            pygame.quit()


if __name__ == "__main__":
    raise SystemExit(main())
