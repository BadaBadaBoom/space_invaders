"""Headless smoke tests and invariant checks."""

from __future__ import annotations

import json
import random
from array import array
from pathlib import Path

import pygame

from assets import make_pulp_background
from config import (
    ALIEN_BULLET_SPEED,
    ALIEN_H,
    ALIEN_W,
    AVATAR_SHEET,
    BOSS_ENTRY_TIME,
    BOSS_EVERY,
    BOSS_H,
    BOSS_HP_BASE,
    BOSS_LABELS,
    BOSS_MODULE_HP,
    BOSS_SCORE_BASE,
    BOSS_W,
    BOSS_Y,
    BOMBER_COL,
    BOMBER_POINTS_BONUS,
    BOMBER_ROW,
    BOMBER_START_WAVE,
    CHAIN_MAX_MULTIPLIER,
    CLASSIC_GREEN,
    COLS,
    COMBO_WINDOW,
    COMMANDER_COL,
    COMMANDER_POINTS_BONUS,
    COMMANDER_ROW,
    COMMANDER_START_WAVE,
    COVER_FADE_TIME,
    DASH_COOLDOWN,
    DASH_END_GRACE,
    DASH_SPEED,
    DASH_TAP_WINDOW,
    DASH_TIME,
    DIVE_MAX_GROUP,
    DIVE_MAX_VY,
    DIVE_START_VY,
    DRIFTER_LIFE,
    DRIFTER_POINTS,
    DRIFTER_POINTS_MIN,
    DRIFTER_RESPAWN,
    DRIFTER_SIZE,
    DRIFTER_SPAWN_DELAY,
    DROP_DISTANCE,
    FLOOR_Y,
    GAMEOVER_ARTICLE_DELAY,
    GAMEOVER_FADE,
    HEIGHT,
    HELP_PAGES,
    HURT_FLASH_TIME,
    LANDING_Y,
    LEADERBOARD_SIZE,
    LEADERBOARD_ROWS,
    LEFT_WALL,
    MINE_MAX,
    MINE_POINTS,
    MINE_SIZE,
    MUZZLE_FLASH_TIME,
    MUTATOR_FRENZY_DIVE_SCALE,
    MUTATOR_OVERCHARGE_SCORE_SCALE,
    MUTATOR_START_WAVE,
    PINCER_GAP,
    PLAYER_BULLET_SPEED,
    PLAYER_FIRE_COOLDOWN,
    PLAYER_H,
    PLAYER_W,
    POWERUP_COLORS,
    POWERUP_KINDS,
    POWERUP_LABELS,
    POWERUP_RAPID_SCALE,
    POWERUP_RAPID_TIME,
    POWERUP_SIZE,
    POWERUP_TRIPLE_TIME,
    RIGHT_WALL,
    ROW_COLORS,
    ROW_POINTS,
    ROWS,
    RECORD_BANNER_TIME,
    SHIELD_BLINK_TIME,
    SHIELD_COLS,
    SHIELD_ROWS,
    SHIELD_Y,
    SHIELDER_ARMOR,
    SHIELDER_POINTS_BONUS,
    SHIELDS,
    SIEGE_FIRE_SCALE,
    SHAKE_DRIFTER,
    SHAKE_LIFE_LOST,
    SHAKE_MAX,
    SHAKE_RECORD,
    SHAKE_BANNER,
    SHAKE_BOSS_RAGE,
    SHAKE_UFO,
    TURRET_AIM_TIME,
    TURRET_COLS,
    TURRET_FIRE_MAX,
    TURRET_FIRE_MIN,
    TURRET_POINTS_BONUS,
    TURRET_WAVE_SCALE,
    UFO_FIRST_DELAY,
    UFO_POINTS,
    UFO_RESPAWN,
    UFO_SPEED_MIN,
    UFO_Y,
    UI_COLOR,
    UI_RECORD,
    WAVE_INTRO_BOSS_TIME,
    WAVE_INTRO_TIME,
    WAVE_MEDAL_BONUSES,
    WAVE_SCRIPT_DETAILS,
    WAVE_SCRIPT_SHORT,
    WIDTH,
)
from deps import metal, np
from entities import Alien, Bullet, Drifter, Mine, PowerUp, Shield, Ufo
from game import Game
from leaderboard import Leaderboard, _score_order
from modes import MODE_LABELS, MODES, SCORE_BOARDS, today_key
from profile import (DEFAULT_PROFILE, load_profile, record_run, save_profile)
from render import alien_look
from settings import (DEFAULT_SETTINGS, SETTINGS_ITEMS, load_settings,
                      save_settings)
from config import SHIP_PALETTES


def selftest(seconds: float) -> int:
    """Headless smoke test: play with pseudo-random input and assert invariants."""
    import os
    import tempfile

    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    tempdir = tempfile.TemporaryDirectory(prefix="space_invaders_selftest_")
    scores = Leaderboard(Path(tempdir.name) / "leaderboard.json")
    game = Game(seed=1234, leaderboard=scores)
    game.start()

    check_shields(scores)
    check_flow()
    check_wave_scripts()
    check_archetypes_and_mutators()
    check_scoring()
    check_invincible()
    check_help()
    check_settings()
    check_profile()
    check_render_caches()
    check_feel()
    check_leaderboard_landing()
    check_drifters(scores)
    check_ufo()
    check_powerups()
    check_boss(scores)
    check_boss_hazards(scores)
    check_boss_variety()
    check_dash()
    check_divers()
    check_feedback()
    check_leaderboard()
    check_modes()
    check_clear_scores()
    check_record_celebration()
    check_news()
    check_stats()
    check_scaling(game)
    check_crt()
    check_backgrounds(scores)
    check_cover_scenes()
    check_cover_worker()
    check_music()
    check_music_player()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))

    dt = 1 / 60
    frames = int(seconds / dt)
    rng = random.Random(7)
    max_aliens_seen = 0
    waves_seen = 1
    hits = 0
    move = 0
    eroded_seen = False

    for frame in range(frames):
        if frame % 25 == 0:
            move = rng.choice((-1, 0, 0, 1))
        fire = frame % 3 == 0
        if game.state == "gameover":
            game.start()
        game.update(dt, move, fire)
        game.update_effects(dt)
        game.update_feedback(dt)
        game.draw(game.canvas)
        game.present(screen)
        eroded_seen = eroded_seen or any(
            s.alive_cells() < s.cols * s.rows for s in game.shields)
        max_aliens_seen = max(max_aliens_seen, len(game.alive_aliens()))
        waves_seen = max(waves_seen, game.wave)
        hits = max(hits, game.score)
        for b in game.player_bullets + game.alien_bullets:
            r = b.rect()
            assert -50 <= r.x <= WIDTH + 50, f"bullet escaped horizontally: {r}"
            assert -100 <= r.y <= HEIGHT + 100, f"bullet escaped vertically: {r}"
        for a in game.alive_aliens():
            r = a.rect()
            assert LEFT_WALL - DROP_DISTANCE <= r.x <= RIGHT_WALL, f"alien out of bounds: {r}"
            assert 0 <= r.y <= FLOOR_Y + ALIEN_H, f"alien below floor without game over: {r}"
        assert 0 <= game.shots_hit <= game.shots_fired
        assert 0 <= game.bunker_cells_shot <= game.bunker_cells_total
        dx, dy = game.shake_offset()
        assert abs(dx) <= SHAKE_MAX and abs(dy) <= SHAKE_MAX
        assert all(p[4] > 0 for p in game.popups)
        stats = game.run_stats()
        assert 0.0 <= stats["bunker"] <= 100.0
        assert 0.0 <= stats["accuracy"] <= 100.0

    print(f"selftest ok: {frames} frames, max aliens {max_aliens_seen}, "
          f"waves {waves_seen}, score {hits}, state {game.state}, "
          f"shields eroded: {eroded_seen}")
    tempdir.cleanup()
    game.shutdown()
    pygame.quit()
    return 0


def check_flow() -> None:
    """Wave cards freeze play, the death beat fires, and cards fade out."""
    game = Game(seed=31)
    game.start()
    assert game.wave_intro_time == WAVE_INTRO_TIME, "wave 1 skipped its card"
    start_x = game.aliens[0].x
    game.update(1 / 60)
    assert game.aliens[0].x == start_x, "the fleet moved under the wave card"
    # Pausing freezes the card with the rest of the game.
    game.state = "paused"
    frozen = game.wave_intro_time
    game.update_feedback(1.0)
    assert game.wave_intro_time == frozen, "wave card expired during pause"
    game.state = "playing"
    game.update_feedback(WAVE_INTRO_TIME + 0.01)
    assert game.wave_intro_time == 0.0, "wave card never expired"
    game.update(1 / 60)
    assert game.aliens[0].x != start_x, "the fleet stayed frozen after the card"

    # Clearing a wave starts the next card and pays its bonus when it lifts.
    game.popups = []
    game.next_wave()
    gold_bonus = 100 + WAVE_MEDAL_BONUSES["gold"]
    assert game.wave_intro_time == WAVE_INTRO_TIME
    assert game.wave_intro_bonus == gold_bonus
    assert game.last_wave_medal == "gold"
    assert "GOLD" in game.wave_intro_subtitle
    game.update_feedback(WAVE_INTRO_TIME + 0.01)
    assert game.wave_intro_bonus == 0
    assert any(p[2] == f"+{gold_bonus}" for p in game.popups), (
        "wave bonus never popped")

    # Boss waves get the longer warning card.
    game.wave = 4
    game.next_wave()
    assert game.boss is not None and game.wave == 5
    assert game.wave_intro_time == WAVE_INTRO_BOSS_TIME
    assert game.wave_intro_boss and "CAPITAL" in game.wave_intro_subtitle

    # Losing a life leaves a burst at the old position and a red vignette.
    game = Game(seed=32)
    game.start()
    game.wave_intro_time = 0.0
    game.lives = 3
    game.flashes.clear()
    game.rings.clear()
    game.debris.clear()
    game.player.x = LEFT_WALL
    old_x = game.player.x
    game.player_hit()
    assert game.lives == 2
    assert game.flashes and game.rings and game.debris, "ship died invisibly"
    assert game.hurt_flash == HURT_FLASH_TIME
    assert game.player.x == WIDTH / 2 - PLAYER_W / 2
    assert old_x != game.player.x, "test did not move the ship"
    game.update_feedback(HURT_FLASH_TIME + 0.01)
    assert game.hurt_flash == 0.0, "hurt vignette never expired"
    game.draw(game.canvas)

    # The pause screen gets a full summary without crashing.
    game.state = "paused"
    game.music_genre = "synthwave"
    game.music_enabled = True
    game.music_volume_percent = 70
    game.draw(game.canvas)
    game.state = "playing"

    # The game-over card fades in over the death beat.
    game.lives = 1
    game.player_hit()
    assert game.state == "gameover"
    assert game.game_over_time == 0.0
    assert game.article_input_lock == GAMEOVER_ARTICLE_DELAY
    game.update_feedback(GAMEOVER_FADE / 2)
    assert 0.0 < game.game_over_time < GAMEOVER_FADE
    assert 0.0 < game.article_input_lock < GAMEOVER_ARTICLE_DELAY
    game.draw(game.canvas)
    game.update_feedback(GAMEOVER_FADE)
    assert game.game_over_time == GAMEOVER_FADE
    assert game.article_input_lock == 0.0


def check_wave_scripts() -> None:
    """Pincer, turret and siege waves add readable, bounded new threats."""
    game = Game(seed=81)
    game.start()
    assert game.wave_script == ""
    assert all(a.role == "grunt" and a.armor == 0
               for a in game.aliens), "wave 1 stopped being classic"

    # Pincer: a wide central corridor with a shielder guarding each side.
    game.wave = 2
    game.spawn_wave()
    assert game.wave_script == "pincer"
    assert len(game.alive_aliens()) == COLS * ROWS
    left = next(a for a in game.aliens if a.col == COLS // 2 - 1)
    right = next(a for a in game.aliens if a.col == COLS // 2)
    gap = right.x - (left.x + ALIEN_W)
    assert gap == PINCER_GAP, f"pincer gap was {gap}, expected {PINCER_GAP}"
    shielders = [a for a in game.aliens if a.role == "shielder"]
    assert len(shielders) == 2
    assert all(a.armor == SHIELDER_ARMOR for a in shielders)
    assert all(a.row == ROWS - 1 for a in shielders)
    game.draw(game.canvas)

    # A shielder absorbs the first hit, then dies normally for a bonus.
    target = shielders[0]
    target.x, target.y = 400, 300
    game.score = 0
    game.shots_fired = 2
    game.shots_hit = 0
    game.combo = 0
    game.combo_time = 0.0
    game.player_bullets = [Bullet(target.x + 4, target.y + 4,
                                  -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert target.alive and target.armor == 0, "shield did not absorb one hit"
    assert game.score == 0 and game.shots_hit == 1
    game.player_bullets = [Bullet(target.x + 4, target.y + 4,
                                  -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert not target.alive, "the second hit did not kill the shielder"
    assert game.score == ROW_POINTS[target.row] + SHIELDER_POINTS_BONUS
    assert game.shots_hit == 2

    # Turret nest: back-row turrets lock on, telegraph, then fire diagonally.
    game.wave = 3
    game.spawn_wave()
    assert game.wave_script == "turret"
    turrets = [a for a in game.aliens if a.role == "turret"]
    assert len(turrets) == len(TURRET_COLS)
    assert all(a.row == 0 for a in turrets)
    game.wave_intro_time = 0.0
    game.player.x = LEFT_WALL
    game.alien_bullets = []
    game.turret_timer = 0.0
    game.update_turrets(1 / 60)
    charging = [a for a in turrets if a.charge > 0]
    assert len(charging) == 1, "turret never began its lock"
    assert charging[0].aim_x == game.player.center_x
    game.draw(game.canvas)      # lock ring and target reticle paint
    game.update_turrets(TURRET_AIM_TIME + 0.01)
    aimed = [b for b in game.alien_bullets if b.kind == "turret"]
    assert len(aimed) == 1, "turret never fired"
    shot = aimed[0]
    assert shot.vx < 0 and shot.vy > 0, "turret shot was not aimed at the ship"
    assert (TURRET_FIRE_MIN * TURRET_WAVE_SCALE
            <= game.turret_timer
            <= TURRET_FIRE_MAX * TURRET_WAVE_SCALE)

    # Siege waves keep the classic cast but shorten the ordinary fire timer.
    game.wave = 4
    game.spawn_wave()
    assert game.wave_script == "siege"
    assert all(a.role == "grunt" for a in game.aliens)
    assert game.alien_fire_scale() == SIEGE_FIRE_SCALE
    game.draw(game.canvas)

    # Boss waves stay script-free, and the cycle resumes afterwards.
    game.wave = 5
    game.spawn_wave()
    assert game.boss is not None and game.wave_script == ""
    assert game.wave_script_for(6) == "pincer"
    assert game.wave_script_for(7) == "turret"
    assert game.wave_script_for(8) == "siege"

    # Every script names itself on the intro card, and the title still fits.
    for wave, script in ((2, "pincer"), (3, "turret"), (4, "siege")):
        game.wave = wave
        game.spawn_wave()
        game.begin_wave_intro(cleared=False)
        assert WAVE_SCRIPT_SHORT[script] in game.wave_intro_title
        assert game.wave_intro_detail == WAVE_SCRIPT_DETAILS[script]
        title = game.font_big.render(game.wave_intro_title, True,
                                     (255, 255, 255))
        assert title.get_width() <= WIDTH - 24, (
            f"{game.wave_intro_title!r} is too wide for the card")


def check_archetypes_and_mutators() -> None:
    """Commander, bomber mines, and the three later wave mutators."""
    game = Game(seed=91)
    game.start()

    # Commander: one back-row target, faster ordinary fire while alive.
    game.wave = COMMANDER_START_WAVE
    game.spawn_wave()
    commander = next(a for a in game.aliens if a.role == "commander")
    assert commander.row == COMMANDER_ROW and commander.col == COMMANDER_COL
    assert game.commander_alive()
    scale_with_aura = game.alien_fire_scale()
    commander.alive = False
    assert not game.commander_alive()
    assert game.alien_fire_scale() > scale_with_aura

    # The commander pays its bonus when shot.
    game.wave = COMMANDER_START_WAVE
    game.spawn_wave()
    game.wave_intro_time = 0.0
    commander = next(a for a in game.aliens if a.role == "commander")
    commander.x, commander.y = 400, 300
    game.score = 0
    game.player_bullets = [Bullet(404, 304, -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert not commander.alive
    assert game.score == ROW_POINTS[commander.row] + COMMANDER_POINTS_BONUS
    game.draw(game.canvas)

    # Bomber: one mid-row alien drops bounded, shootable mines.
    game.wave = BOMBER_START_WAVE
    game.spawn_wave()
    assert game.wave_script == "siege"
    bomber = next(a for a in game.aliens if a.role == "bomber")
    assert bomber.row == BOMBER_ROW and bomber.col == BOMBER_COL
    assert bomber.drop_timer > 0
    game.wave_intro_time = 0.0
    game.mines = []
    bomber.drop_timer = 0.0
    game.update_bombers(1 / 60)
    assert len(game.mines) == 1, "bomber dropped no mine"
    game.draw(game.canvas)      # bomb-bay and mine sprites paint

    # A shot mine pays MINE_POINTS and is consumed.
    mine = game.mines[0]
    mine.x, mine.y = 400, 300
    game.score = 0
    game.shots_hit = 0
    game.combo = 0
    game.combo_time = 0.0
    game.player_bullets = [Bullet(404, 304, -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert not game.mines
    assert game.score == MINE_POINTS
    assert game.shots_hit == 1

    # The bomber holds fire once the mine field is full.
    game.mines = [Mine(120 + i * 24, 300) for i in range(MINE_MAX)]
    bomber.drop_timer = 0.0
    game.update_bombers(1 / 60)
    assert len(game.mines) == MINE_MAX
    game.mines = []

    # Mines crack bunkers and cost a life on contact.
    bunker = game.shields[0]
    game.mines = [Mine(bunker.x + bunker.width / 2 - MINE_SIZE / 2,
                       bunker.y - 8)]
    before = bunker.alive_cells()
    game.update_mines(0.5)
    assert bunker.alive_cells() < before
    assert not game.mines

    game.mines = [Mine(game.player.x, game.player.y)]
    game.lives = 3
    game.player.invulnerable = 0.0
    game.invincible = False
    game.check_collisions()
    assert game.lives == 2 and not game.mines

    # Mutator rotation skips boss waves and resumes cleanly.
    game = Game(seed=92)
    game.start()
    assert game.wave_mutator_for(MUTATOR_START_WAVE - 1) == ""
    assert game.wave_mutator_for(MUTATOR_START_WAVE) == "frenzy"
    assert game.wave_mutator_for(10) == ""
    assert game.wave_mutator_for(11) == "overcharge"
    assert game.wave_mutator_for(12) == "convoy"
    assert game.wave_mutator_for(13) == "frenzy"
    assert game.wave_mutator_for(15) == ""
    assert game.wave_mutator_for(16) == "convoy"

    # FRENZY shortens dive waits and announces itself.
    game.wave = 9
    game.spawn_wave()
    assert game.wave_mutator == "frenzy"
    assert game.dive_interval_scale() == MUTATOR_FRENZY_DIVE_SCALE
    game.begin_wave_intro(cleared=False)
    assert "FRENZY" in game.wave_intro_subtitle
    assert "DIVES COME FASTER" in game.wave_intro_detail
    title = game.font_big.render(game.wave_intro_title, True, (255, 255, 255))
    assert title.get_width() <= WIDTH - 24
    detail = game.font_tiny.render(game.wave_intro_detail, True,
                                   (255, 255, 255))
    assert detail.get_width() <= WIDTH - 24
    game.draw(game.canvas)

    # OVERCHARGE lifts both ordinary fire and kill payouts.
    game.wave = 11
    game.spawn_wave()
    assert game.wave_mutator == "overcharge"
    assert game.score_scale() == MUTATOR_OVERCHARGE_SCORE_SCALE
    target = next(a for a in game.aliens if a.role == "grunt")
    target.x, target.y = 400, 300
    game.score = 0
    game.combo = 0
    game.combo_time = 0.0
    game.player_bullets = [Bullet(404, 304, -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    expected = int(ROW_POINTS[target.row]
                   * MUTATOR_OVERCHARGE_SCORE_SCALE + 0.5)
    assert game.score == expected
    game.begin_wave_intro(cleared=False)
    assert "OVERCHARGE" in game.wave_intro_subtitle
    detail = game.font_tiny.render(game.wave_intro_detail, True,
                                   (255, 255, 255))
    assert detail.get_width() <= WIDTH - 24
    game.draw(game.canvas)

    # The cleared-wave card also names the new mutator without overflowing.
    game.last_wave_detail = "ACC 100%    BEST ×8    99.9s"
    game.last_wave_medal = "gold"
    game.last_wave_bonus = 500
    game.begin_wave_intro(cleared=True)
    assert "OVERCHARGE" in game.wave_intro_detail
    detail = game.font_tiny.render(game.wave_intro_detail, True,
                                   (255, 255, 255))
    assert detail.get_width() <= WIDTH - 24

    # CONVOY sends an escort saucer that always leaves a capsule.
    game.wave = 12
    game.spawn_wave()
    assert game.wave_mutator == "convoy"
    assert game.ufo is None and game.ufo_timer <= 0.35
    game.update_ufo(0.4)
    assert game.ufo is not None and game.ufo.escort
    game.powerups = []
    game.hit_ufo()
    assert game.powerups, "convoy saucer dropped no capsule"
    game.begin_wave_intro(cleared=False)
    assert "CONVOY" in game.wave_intro_subtitle
    detail = game.font_tiny.render(game.wave_intro_detail, True,
                                   (255, 255, 255))
    assert detail.get_width() <= WIDTH - 24
    game.begin_wave_intro(cleared=True)
    assert "CONVOY" in game.wave_intro_detail
    detail = game.font_tiny.render(game.wave_intro_detail, True,
                                   (255, 255, 255))
    assert detail.get_width() <= WIDTH - 24

    # The first commander and bomber introductions carry a short hint.
    game.wave = COMMANDER_START_WAVE
    game.spawn_wave()
    game.begin_wave_intro(cleared=False)
    assert "COMMANDER" in game.wave_intro_detail
    game.wave = BOMBER_START_WAVE
    game.spawn_wave()
    game.begin_wave_intro(cleared=False)
    assert "BOMBER" in game.wave_intro_detail


def check_scoring() -> None:
    """Chains multiply points, waves earn medals, and grades summarise runs."""
    game = Game(seed=63)
    game.start()
    game.wave_intro_time = 0.0
    game.score = 0
    game.combo = 0
    game.combo_time = 0.0
    game.best_chain = 0
    game.wave_best_chain = 0

    points, combo = game.score_kill(10)
    assert (points, combo) == (10, 1)
    points, combo = game.score_kill(10)
    assert (points, combo) == (20, 2)
    points, combo = game.score_kill(10)
    assert (points, combo) == (30, 3)
    assert game.score == 60
    assert game.best_chain == 3 and game.wave_best_chain == 3

    game.combo = CHAIN_MAX_MULTIPLIER + 2
    game.combo_time = COMBO_WINDOW
    points, combo = game.score_kill(10)
    assert points == 10 * CHAIN_MAX_MULTIPLIER
    assert combo == CHAIN_MAX_MULTIPLIER + 3
    assert game.best_chain == combo

    # A medal is based on lives and bunker damage, not raw score.
    game = Game(seed=64)
    game.start()
    current_cells = sum(s.alive_cells() for s in game.shields)
    game.wave_start_bunker_cells = current_cells
    game.wave_start_lives = game.lives
    medal, bonus, detail = game.evaluate_wave()
    assert medal == "gold" and bonus == WAVE_MEDAL_BONUSES["gold"]
    assert detail and "BEST" in detail

    game.wave_start_bunker_cells = current_cells + max(
        1, current_cells // 10)
    medal, bonus, _ = game.evaluate_wave()
    assert medal == "silver" and bonus == WAVE_MEDAL_BONUSES["silver"]

    game.wave_start_bunker_cells = current_cells + max(
        1, current_cells // 4)
    medal, bonus, _ = game.evaluate_wave()
    assert medal == "bronze" and bonus == WAVE_MEDAL_BONUSES["bronze"]

    game.lives -= 1
    medal, bonus, _ = game.evaluate_wave()
    assert medal == "" and bonus == 0

    # Clearing a wave pays the base bonus plus the medal.
    game = Game(seed=65)
    game.start()
    game.next_wave()
    assert game.last_wave_medal == "gold"
    assert game.score == 100 + WAVE_MEDAL_BONUSES["gold"]
    assert game.gold_medals == 1

    # Grade combines score, accuracy, bunker preservation, chains and medals.
    game = Game(seed=66)
    game.start()
    assert game.run_grade() == "D"
    game.score = 16000
    game.shots_fired = 100
    game.shots_hit = 100
    game.bunker_cells_total = 100
    game.bunker_cells_shot = 0
    game.best_chain = 10
    game.gold_medals = 3
    game.silver_medals = 2
    game.bronze_medals = 1
    assert game.run_grade() == "S"
    entry = game.score_entry()
    assert entry["grade"] == "S"


def check_invincible() -> None:
    """The I test shield survives damage, landings and restarts."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="si_invincible_") as folder:
        board = Leaderboard(Path(folder) / "scores.json")
        game = Game(seed=64, leaderboard=board)
        game.start()
        game.wave_intro_time = 0.0
        assert not game.invincible
        assert game.toggle_invincible()
        assert game.invincible
        lives = game.lives

        # Direct damage and an enemy bullet both bounce off.
        game.player.invulnerable = 0.0
        game.player_hit()
        assert game.lives == lives and game.state == "playing"
        game.alien_bullets = [Bullet(game.player.center_x, game.player.y,
                                     ALIEN_BULLET_SPEED, False)]
        game.check_collisions()
        assert game.lives == lives
        assert len(game.alien_bullets) == 1, (
            "invincible ship swallowed an enemy bullet")
        game.draw(game.canvas)
        probe = pygame.Surface((WIDTH, HEIGHT))
        probe.fill((0, 0, 0))
        game.draw_player(probe)
        px = int(game.player.x)
        py = int(game.player.y)
        glow = probe.get_at((px - 4, py + PLAYER_H // 2))
        assert glow.r > 150 and glow.r > glow.g + 40, (
            "invincible ship has no red outline")

        # The landing line cannot end a test run either.
        for alien in game.aliens:
            alien.y = LANDING_Y
        game.update(1 / 60)
        assert game.state == "playing", (
            "invincible run ended at the landing line")

        # It survives a restart and can be switched off.
        game.start()
        assert game.invincible, "test shield was cleared by restart"
        game.wave_intro_time = 0.0
        assert not game.toggle_invincible()
        for alien in game.aliens:
            alien.y = LANDING_Y
        game.update(1 / 60)
        assert game.state == "gameover"


def check_help() -> None:
    """H opens a frozen help card with an illustration of every power-up."""
    game = Game(seed=61)
    game.start()
    game.wave_intro_time = 0.0
    fleet_x = game.aliens[0].x
    game.toggle_help()
    assert game.state == "help"
    assert game.help_return_state == "playing"
    game.update(1 / 60, 1, True)
    assert game.aliens[0].x == fleet_x, "the fight advanced behind the help card"
    game.draw(game.canvas)

    # Every guide page paints, and the page controls wrap cleanly.
    assert game.help_page == 0
    for page in range(len(HELP_PAGES)):
        game.set_help_page(page)
        assert game.help_page == page
        game.draw(game.canvas)
    game.cycle_help_page(1)
    assert game.help_page == 0
    game.cycle_help_page(-1)
    assert game.help_page == len(HELP_PAGES) - 1

    # The field-guide artwork is cached and non-empty.
    assert game.enemy_help_icon("grunt") is game.enemy_help_icon("grunt")
    assert game.enemy_help_icon("turret").get_height() > ALIEN_H
    assert game.wave_help_icon("pincer").get_size() == (48, 40)
    assert game.wave_help_icon("convoy") is game.wave_help_icon("convoy")
    assert game.boss_help_icon("hive").get_width() == 100
    assert game.scoring_help_icon("grade") is game.scoring_help_icon("grade")
    roamer = game.enemy_help_icon("roamer")
    assert game.enemy_help_icon("roamer") is roamer
    assert roamer.get_size() == (ALIEN_W + 12, ALIEN_H + 22)

    for kind in POWERUP_KINDS:
        assert kind in POWERUP_LABELS and kind in POWERUP_COLORS
        icon = game._powerup_icon(kind)
        assert icon.get_width() >= POWERUP_SIZE * 2, "power-up icon is too small"
        assert game._powerup_icon(kind) is icon, "power-up icon was rebuilt"
    assert len(game._help_icons) == len(POWERUP_KINDS)

    game.close_help()
    assert game.state == "playing"
    # Closing outside the card is harmless.
    game.close_help()
    assert game.state == "playing"

    # Every screen that can open the card gets the same state back.
    for state in ("title", "paused", "gameover", "scores"):
        game.state = state
        game.toggle_help()
        assert game.state == "help" and game.help_return_state == state
        game.draw(game.canvas)
        game.close_help()
        assert game.state == state, f"help did not return to {state}"


def check_settings() -> None:
    """Settings persist, clamp bad input, and drive accessibility behaviour."""
    import json
    import tempfile

    with tempfile.TemporaryDirectory(prefix="si_settings_") as tmp:
        path = Path(tmp) / "settings.json"
        values = dict(DEFAULT_SETTINGS)
        values.update({"music_volume": 0.7, "music_muted": True,
                       "crt_preset": "high", "crt_intensity": 0.6,
                       "shake": 0.25, "flashes": False,
                       "colorblind": True})
        save_settings(values, path)
        loaded = load_settings(path)
        assert loaded == values, "settings did not round-trip"
        assert load_settings(Path(tmp) / "missing.json") == DEFAULT_SETTINGS

        path.write_text(json.dumps({
            "music_volume": 9,
            "crt_intensity": -2,
            "crt_preset": "nope",
            "shake": "bad",
            "flashes": "yes",
        }), encoding="utf-8")
        clamped = load_settings(path)
        assert clamped["music_volume"] == 1.0
        assert clamped["crt_intensity"] == 0.0
        assert clamped["crt_preset"] == DEFAULT_SETTINGS["crt_preset"]
        assert clamped["shake"] == DEFAULT_SETTINGS["shake"]
        assert clamped["flashes"] is DEFAULT_SETTINGS["flashes"]

        game = Game(seed=9, settings={"shake": 0.0, "flashes": False,
                                      "colorblind": True})
        game.start()
        game.wave_intro_time = 0.0
        game.shake_energy = 0.0
        game.add_shake(10.0)
        assert game.shake_energy == 0.0, "shake setting was ignored"
        game.settings["shake"] = 0.5
        game.add_shake(10.0)
        assert game.shake_energy == 5.0, "shake scale was not applied"
        game.settings["shake"] = 0.0

        game.open_settings()
        assert game.state == "settings"
        assert game.settings_return_state == "playing"
        game.adjust_setting(1)
        assert game.settings["shake"] == 0.25
        assert game.settings_dirty
        flash_index = SETTINGS_ITEMS.index("flashes")
        game.settings_index = flash_index
        game.adjust_setting(1)
        assert game.settings["flashes"] is True
        game.settings_index = SETTINGS_ITEMS.index("colorblind")
        game.activate_setting()
        assert game.settings["colorblind"] is False
        game.draw(game.canvas)      # settings card paints
        game.settings_index = len(SETTINGS_ITEMS) - 1
        game.activate_setting()
        assert game.state == "playing"

        for state in ("title", "paused", "gameover", "scores"):
            game.state = state
            game.open_settings()
            assert game.state == "settings"
            game.draw(game.canvas)
            game.close_settings()
            assert game.state == state, f"settings did not return to {state}"


def check_profile() -> None:
    """Profile totals unlock achievements and cosmetic palettes."""
    import tempfile

    class Run:
        score = 42000
        wave = 12
        mode = "classic"
        bosses_killed = 3
        modules_destroyed = 10
        gold_medals = 5
        silver_medals = 2
        bronze_medals = 1

        @staticmethod
        def run_grade() -> str:
            return "S"

    with tempfile.TemporaryDirectory(prefix="si_profile_") as tmp:
        path = Path(tmp) / "profile.json"
        profile = load_profile(path)
        assert profile["runs"] == 0
        assert profile["unlocked_palettes"] == ["classic"]
        new_palettes, new_achievements = record_run(profile, Run())
        assert set(new_palettes) == {"ice", "solar", "violet"}
        assert profile["runs"] == 1
        assert profile["best_score"] == 42000
        assert profile["best_wave"] == 12
        assert profile["classic_runs"] == 1
        assert {"first_run", "wave10", "boss1", "module10",
                "gold1", "srank", "classic1"}.issubset(
                    set(profile["achievements"]))
        save_profile(profile, path)
        loaded = load_profile(path)
        assert loaded["unlocked_palettes"] == profile["unlocked_palettes"]
        assert loaded["achievements"] == profile["achievements"]

        # Replaying without new milestones does not duplicate unlocks.
        class QuietRun:
            score = 10
            wave = 1
            mode = "standard"
            bosses_killed = 0
            modules_destroyed = 0
            gold_medals = 0
            silver_medals = 0
            bronze_medals = 0

            @staticmethod
            def run_grade() -> str:
                return "C"

        new_palettes, new_achievements = record_run(loaded, QuietRun())
        assert new_palettes == [] and new_achievements == []
        assert loaded["runs"] == 2

        # Any scored run advances the day streak once; extra same-day runs
        # do not double-count it.
        class StandardRun:
            score = 1000
            wave = 3
            mode = "standard"
            bosses_killed = 0
            modules_destroyed = 0
            gold_medals = 0
            silver_medals = 0
            bronze_medals = 0

            @staticmethod
            def run_grade() -> str:
                return "B"

        record_run(loaded, StandardRun(), day_key="2026-12-09")
        assert loaded["daily_claimed"] == "2026-12-09"
        assert loaded["daily_streak"] == 1
        daily_runs = loaded["daily_runs"]
        record_run(loaded, StandardRun(), day_key="2026-12-09")
        assert loaded["daily_streak"] == 1
        assert loaded["daily_runs"] == daily_runs + 1
        StandardRun.mode = "classic"
        record_run(loaded, StandardRun(), day_key="2026-12-10")
        assert loaded["daily_streak"] == 2
        assert loaded["classic_runs"] == 2
        record_run(loaded, StandardRun(), day_key="2026-12-12")
        assert loaded["daily_streak"] == 1
        save_profile(loaded, path)
        assert load_profile(path)["daily_streak"] == 1

        # Both modes post to their own board and the mixed Daily board.
        board = Leaderboard(Path(tmp) / "daily_board.json")
        run_game = Game(mode="standard", leaderboard=board)
        run_game.score = 999
        run_game.wave = 3
        run_game.pending_record = True
        run_game.record_score()
        assert run_game.last_rank == 1
        assert run_game.last_daily_rank == 1
        assert len(board.entries) == 1
        daily = board.entries_for("daily", today_key())
        assert len(daily) == 1 and daily[0]["mode"] == "standard"
        assert "STANDARD" in run_game.share_text()
        assert str(run_game.score) in run_game.share_text()

        game = Game(settings={"palette": "ice",
                              "unlocked_palettes": ["classic", "ice"]})
        assert game.ship_colour() == SHIP_PALETTES["ice"]
        game.open_settings()
        game.settings_index = SETTINGS_ITEMS.index("palette")
        game.adjust_setting(1)
        assert game.settings["palette"] == "classic"
        game.adjust_setting(-1)
        assert game.settings["palette"] == "ice"
        game.draw(game.canvas)
        game.close_settings()

        game.profile = loaded
        game.toggle_help()
        game.set_help_page(5)
        game.draw(game.canvas)
        assert game.help_page == 5


def check_render_caches() -> None:
    """Stable paint work is cached, stays distinct, and invalidates correctly."""
    game = Game(seed=71)
    game.start()
    game.wave_intro_time = 0.0
    assert game.font_hud.get_height() < game.font_small.get_height(), (
        "HUD score font was not reduced")

    # Labels are shared per font/text/colour and never across colours.
    first = game.text(game.font_small, "CACHE TEST", UI_COLOR)
    assert game.text(game.font_small, "CACHE TEST", UI_COLOR) is first
    assert game.text(game.font_small, "CACHE TEST", UI_RECORD) is not first
    assert game.text(game.font_tiny, "CACHE TEST", UI_COLOR) is not first

    # Grade ratings are cached by grade and star size.
    rating_a = game.grade_rating("A", 8)
    assert game.grade_rating("A", 8) is rating_a
    assert rating_a.get_size() == (48, 8)
    assert game.grade_rating("B", 8) is not rating_a
    assert game.grade_rating("A", 6).get_width() < rating_a.get_width()

    # Invader sprites cache per look/colour/frame and cover their full paint
    # area, including headgear above and the widest leg pose below the box.
    look = alien_look(5)
    sprite = game.alien_sprite(ROW_COLORS[0], 1, look)
    assert game.alien_sprite(ROW_COLORS[0], 1, look) is sprite
    assert game.alien_sprite(ROW_COLORS[1], 1, look) is not sprite
    assert sprite.get_size() == (ALIEN_W, ALIEN_H + 3)

    # Classic mode has the 1978 sprites at a 3x pixel scale, plus the cannon.
    classic = Game(seed=72, mode="classic")
    classic.start()
    squid = classic.classic_invader_sprite(0, 0)
    assert classic.classic_invader_sprite(0, 0) is squid
    assert squid.get_size() == (24, 24)
    assert classic.classic_invader_sprite(1, 0).get_size() == (33, 24)
    assert classic.classic_invader_sprite(3, 0).get_size() == (36, 24)
    cannon = classic.arcade_cannon_sprite()
    assert classic.arcade_cannon_sprite() is cannon
    assert cannon.get_size() == (39, 24)
    assert classic.ship_colour() == CLASSIC_GREEN
    classic.draw(classic.canvas)

    # A cover is composited with the gradient once; the fading cover gets its
    # own cached composite, and the cache never keeps more than two covers.
    old_cover = pygame.Surface((WIDTH, HEIGHT))
    old_cover.fill((30, 20, 50))
    old_cover.set_alpha(64)
    game.pulp_bg = pygame.Surface((WIDTH, HEIGHT))
    game.pulp_bg.fill((8, 10, 20))
    game.adopt_cover(old_cover)
    game._backdrop(game.pulp_bg)
    base = game._backdrop(old_cover)
    assert game._backdrop(old_cover) is base
    assert game._backdrop(game._bg_prev) is not base
    game._bg_fade = COVER_FADE_TIME / 2
    game.draw(game.canvas)
    for i in range(3):
        cover = pygame.Surface((WIDTH, HEIGHT))
        cover.fill((20 + i * 20, 30, 40))
        game.adopt_cover(cover)
        game._backdrop(cover)
    assert len(game._bg_composites) <= 2, "backdrop cache grew unbounded"

    # The finished game-over card is reused while only its fade changes, and
    # rebuilt when the contents do.
    game.state = "gameover"
    game.story = None
    game.last_rank = None
    game.game_over_time = GAMEOVER_FADE / 2
    game.draw(game.canvas)
    layer = game._gameover_layer
    assert layer is not None
    game.game_over_time = GAMEOVER_FADE
    game.draw(game.canvas)
    assert game._gameover_layer is layer, "fade rebuilt the game-over card"
    game.score += 1
    game.draw(game.canvas)
    assert game._gameover_layer is not layer, "score change reused the old card"

    # The waiting panel has its own card contents.
    scored_layer = game._gameover_layer
    game.story_loading = True
    game.draw(game.canvas)
    assert game._gameover_layer is not scored_layer, (
        "loading state reused the fallback card")
    game.story_loading = False

    # A scaled presentation surface is reused between frames.
    screen = pygame.display.set_mode((1280, 960))
    game.draw(game.canvas)
    game.present(screen)
    scaled = game._scaled
    game.present(screen)
    assert scaled is not None and game._scaled is scaled
    pygame.display.set_mode((WIDTH, HEIGHT))


def check_feel() -> None:
    """Ship motion, kill chains, and the cover crossfade all tick correctly."""
    game = Game(seed=33)
    game.start()
    game.wave_intro_time = 0.0

    # Firing lights the muzzle and sets the movement lean.
    game.update_player(1 / 60, 0, True)
    assert game.player.muzzle == MUZZLE_FLASH_TIME
    assert game.player_bullets, "fire did not create a bullet"
    game.update_player(1 / 60, -1, False)
    assert game.player.move_dir == -1
    game.update_player(1 / 60, 0, False)
    assert game.player.move_dir == 0
    game.update_player(MUZZLE_FLASH_TIME + 0.01, 0, False)
    assert game.player.muzzle == 0.0

    # Kills inside the window chain; letting it lapse clears the chain.
    game.combo = 0
    game.combo_time = 0.0
    assert game.register_kill() == 1
    assert game.register_kill() == 2
    assert game.combo_time == COMBO_WINDOW
    assert "combo2" in game.sounds
    game.update_effects(COMBO_WINDOW + 0.01)
    assert game.combo == 0 and game.combo_time == 0.0
    game.register_kill()
    game.player_hit()
    assert game.combo == 0, "losing a life did not clear the chain"

    # A cover swap crossfades instead of cutting.
    old = pygame.Surface((WIDTH, HEIGHT))
    old.fill((10, 20, 30))
    new = pygame.Surface((WIDTH, HEIGHT))
    new.fill((40, 50, 60))
    game.pulp_bg = old
    game.adopt_cover(new)
    assert game.pulp_bg is new and game._bg_prev is old
    assert game._bg_fade == 0.0
    game.update_feedback(COVER_FADE_TIME / 2)
    assert 0.0 < game._bg_fade < 1.0
    game.update_feedback(COVER_FADE_TIME)
    assert game._bg_prev is None and game._bg_fade == 1.0

    # The attract loop and the new HUD bits paint without raising.
    game.state = "title"
    game.draw(game.canvas)
    game.state = "playing"
    game.player.rapid = 4.0
    game.player.triple = 5.0
    game.combo = 4
    game.combo_time = COMBO_WINDOW / 2
    game.draw(game.canvas)


def check_leaderboard_landing() -> None:
    """Opening the table from game over scrolls to the new run's row."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="si_landing_") as folder:
        board = Leaderboard(Path(folder) / "scores.json")
        for i in range(40):
            board.add({
                "score": 5000 - i * 10,
                "wave": 1 + i % 9,
                "avatars": i % 4,
                "bunker": 10.0,
                "accuracy": 50.0,
            })
        game = Game(seed=41, leaderboard=board)
        game.state = "gameover"
        game.last_rank = 30
        game.show_scores()
        start = game.score_scroll
        assert start > 0, "a low-ranked run opened at the top of the table"
        assert start <= 29 < start + LEADERBOARD_ROWS, (
            "the highlighted row is outside the visible window")
        game.draw(game.canvas)
        game.close_scores()

        # A fresh board from the title still opens at the top.
        game = Game(seed=42)
        game.state = "title"
        game.last_rank = None
        game.show_scores()
        assert game.score_scroll == 0
        game.close_scores()


def check_shields(leaderboard: Leaderboard | None = None) -> None:
    """Direct checks: bunkers exist, stop bullets, and erode gradually."""
    game = Game(seed=5, leaderboard=leaderboard)
    game.start()
    game.wave_intro_time = 0.0
    assert len(game.shields) == SHIELDS

    shield = game.shields[1]
    full = shield.alive_cells()
    assert 0 < full < SHIELD_COLS * SHIELD_ROWS, "shield shape not carved"

    # Classic uses the exact 22 x 16 arcade bitmap and solid green.
    classic = Shield(0, 0, seed=8, classic=True)
    assert classic._row_color(0) == CLASSIC_GREEN
    assert not classic.cells[0][0] and classic.cells[0][11]
    assert classic.cells[15][0] and not classic.cells[15][10]
    classic_game = Game(seed=5, mode="classic")
    classic_game.start()
    assert all(s.classic for s in classic_game.shields)
    assert classic_game.shields[0]._row_color(5) == CLASSIC_GREEN

    probe = Shield(0, 0, seed=8)
    before = probe.alive_cells()
    lost = probe.damage(6, 11)
    assert lost == before - probe.alive_cells() > 0, "damage count is wrong"
    cx = shield.x + shield.width / 2

    # A falling enemy bullet is absorbed by the bunker and chips it.
    game.alien_bullets.append(Bullet(x=cx - 3, y=shield.y - 20,
                                     vy=ALIEN_BULLET_SPEED, from_player=False))
    for _ in range(12):
        game.update(1 / 60)
    assert not game.alien_bullets, "enemy bullet passed through the bunker"
    assert shield.alive_cells() < full, "bunker did not erode"

    # Hits in the same spot tunnel a hole instead of dissolving the whole thing.
    game.player.invulnerable = 99
    for _ in range(10):
        game.alien_bullets.append(Bullet(x=cx - 3, y=shield.y - 2,
                                         vy=ALIEN_BULLET_SPEED, from_player=False))
        game.update(1 / 60)
    assert 0 < shield.alive_cells() < full, "bunker eroded too much or not at all"

    # Player shots chip bunkers too (classic behaviour). Aim at an intact
    # column so the earlier tunnel doesn't swallow the shot.
    before = shield.alive_cells()
    game.player_bullets.append(Bullet(x=cx - 20, y=shield.y + shield.height - 2,
                                      vy=-PLAYER_BULLET_SPEED, from_player=True))
    for _ in range(8):
        game.update(1 / 60)
    assert shield.alive_cells() < before, "player shots did not chip the bunker"

    # Aliens marching through a bunker destroy the cells they touch.
    bunker = game.shields[2]
    before = bunker.alive_cells()
    alien = game.alive_aliens()[0]
    alien.x = bunker.x + 4
    alien.y = bunker.y + 4
    game.update(1 / 60)
    assert bunker.alive_cells() < before, "aliens did not crush the bunker"


def check_drifters(leaderboard: Leaderboard | None = None) -> None:
    """Badges bounce, only your bullets/ship kill them, and one per wave."""
    probe = Game(seed=5, leaderboard=leaderboard)
    if not probe.avatar_tiles:
        print(f"drifters: {AVATAR_SHEET} not found, skipping hazard checks")
        return
    assert len(probe.avatar_tiles) == 6, "expected six avatars on the sheet"
    image, palette = probe.avatar_tiles[0]
    assert image.get_width() > ALIEN_W and image.get_height() > ALIEN_H
    assert palette, "avatar palette came out empty"

    def fresh() -> Game:
        game = Game(seed=5, leaderboard=leaderboard)
        game.start()
        return game

    # Bounces off the arena edges.
    game = fresh()
    drifter = Drifter(image, palette, LEFT_WALL + 1, 300, -100, 40)
    game.drifters = [drifter]
    game.update_drifters(0.05)
    assert drifter.vx > 0 and drifter.x >= LEFT_WALL
    drifter = Drifter(image, palette, 400, FLOOR_Y - 10, 50, 100)
    game.drifters = [drifter]
    game.update_drifters(0.05)
    assert drifter.vy < 0 and drifter.y + drifter.size <= FLOOR_Y

    # A player bullet destroys it, pays points, and makes palette-coloured FX.
    game = fresh()
    game.score = 0
    game.drifters = [Drifter(image, palette, 400, 300, 0, 0)]
    game.player_bullets.append(Bullet(410, 310, -PLAYER_BULLET_SPEED, True))
    game.update_drifters(1 / 60)
    assert not game.drifters and game.score == DRIFTER_POINTS
    assert game.debris and game.rings and game.flashes

    # The younger the badge, the more a bullet kill pays.
    assert Drifter(image, palette, 0, 0, 0, 0).value == DRIFTER_POINTS
    aged = Drifter(image, palette, 0, 0, 0, 0)
    aged.age = DRIFTER_LIFE / 2
    assert aged.fade == 0.5
    assert aged.value == round(
        DRIFTER_POINTS_MIN + (DRIFTER_POINTS - DRIFTER_POINTS_MIN) * 0.5)
    aged.age = DRIFTER_LIFE
    assert aged.fade == 0.0 and aged.value == DRIFTER_POINTS_MIN

    game = fresh()
    game.score = 0
    late = Drifter(image, palette, 400, 300, 0, 0)
    late.age = DRIFTER_LIFE * 0.9
    game.drifters = [late]
    game.player_bullets.append(Bullet(410, 310, -PLAYER_BULLET_SPEED, True))
    game.update_drifters(1 / 60)
    assert not game.drifters
    assert DRIFTER_POINTS_MIN <= game.score < DRIFTER_POINTS

    # At the end of its life it pops harmlessly: no score, no kill credit.
    game = fresh()
    old = Drifter(image, palette, 400, 300, 0, 0)
    old.age = DRIFTER_LIFE - 0.01
    game.drifters = [old]
    debris_before = len(game.debris)
    game.update_drifters(0.02)
    assert not game.drifters, "expired badge stayed in the arena"
    assert game.score == 0 and game.avatars_killed == 0
    assert len(game.debris) > debris_before and game.rings and game.flashes
    assert game.drifter_timer == DRIFTER_RESPAWN

    # Enemy fire is swallowed but does NOT pop the badge.
    game = fresh()
    game.drifters = [Drifter(image, palette, 400, 300, 0, 0)]
    game.alien_bullets.append(Bullet(408, 310, ALIEN_BULLET_SPEED, False))
    game.update_drifters(1 / 60)
    assert game.drifters and not game.alien_bullets

    # Aliens are solid but unharmed: the badge bounces off and survives.
    game = fresh()
    target = game.aliens[0]
    for a in game.aliens:
        if a is not target:
            a.alive = False
    game.drifters = [Drifter(image, palette, target.x - DRIFTER_SIZE + 4,
                             target.y, 80, 0)]
    game.update_drifters(1 / 60)
    assert game.drifters and target.alive
    assert game.drifters[0].vx < 0, "badge did not bounce off the alien"

    # It eats a hole in a bunker and ricochets off it.
    game = fresh()
    bunker = game.shields[1]
    cells = bunker.alive_cells()
    game.drifters = [Drifter(image, palette, bunker.x + 10,
                             bunker.y - DRIFTER_SIZE + 4, 0, 80)]
    game.update_drifters(1 / 60)
    assert game.drifters and bunker.alive_cells() < cells
    assert game.drifters[0].vy < 0, "badge did not bounce off the bunker"

    # It kills the player too.
    game = fresh()
    game.player.invulnerable = 0
    lives = game.lives
    game.drifters = [Drifter(image, palette, game.player.x + 5,
                             game.player.y - 10, 0, 0)]
    game.update_drifters(1 / 60)
    assert not game.drifters and game.lives == lives - 1

    # And one spawns on its own shortly after a wave starts...
    game = fresh()
    game.update_drifters(DRIFTER_SPAWN_DELAY + 0.1)
    assert len(game.drifters) == 1

    # ...but never more than the wave number: 1, 2, 3, ...
    for wave, expected in ((1, 1), (2, 2), (3, 3), (7, 7)):
        game = fresh()
        game.wave = wave
        game.drifters = []
        game.drifter_timer = 0.0
        peak = 0
        for _ in range(60 * 30):
            game.update_drifters(1 / 60)
            game.drifter_timer = 0.0  # try to force a spawn every frame
            peak = max(peak, len(game.drifters))
        assert peak == expected, f"wave {wave}: peak {peak}, expected {expected}"


def check_ufo() -> None:
    """The saucer appears on a timer, crosses, and pays from its table."""
    game = Game(seed=31)
    game.start()
    assert game.ufo is None, "a fresh run starts with no saucer"
    assert 0 < game.ufo_timer <= UFO_FIRST_DELAY[1]

    assert "wail" in game.sounds, "no saucer death cry"
    if pygame.mixer.get_init():
        assert game.sounds["wail"] is not None, "wail failed to synthesize"

    game.ufo_timer = 0.01
    game.update_ufo(0.02)
    ufo = game.ufo
    assert ufo is not None, "saucer never appeared"
    assert ufo.y == UFO_Y
    assert abs(ufo.vx) >= UFO_SPEED_MIN
    assert ufo.points in UFO_POINTS
    assert ufo.x < 0 or ufo.x >= WIDTH - 1, "saucer did not start off-screen"

    # It leaves the far side and another is scheduled.
    game.update_ufo(30.0)
    assert game.ufo is None, "saucer never left the arena"
    assert 0 < game.ufo_timer <= UFO_RESPAWN + 3.0

    # A player bullet brings it down for its listed points.
    game.ufo = Ufo(WIDTH / 2, UFO_Y, 80.0, 300)
    game.score = 0
    game.shots_hit = 0
    game.popups = []
    game.shake_energy = 0.0
    played: list[str] = []
    game.play = played.append
    game.player_bullets = [Bullet(WIDTH / 2 + 10, UFO_Y + 6,
                                  -PLAYER_BULLET_SPEED, True)]
    debris_before = len(game.debris)
    game.check_collisions()
    assert game.ufo is None, "bullet did not down the saucer"
    assert game.score == 300
    assert game.shots_hit == 1
    assert len(game.debris) > debris_before, "no explosion debris"
    assert game.popups and game.popups[-1][2] == "+300"
    assert 0 < game.ufo_timer <= UFO_RESPAWN + 3.0
    assert game.shake_energy == SHAKE_UFO, "saucer kill did not shake"
    assert "wail" in played, "saucer died with the generic blast"
    del game.play

    # Alien fire passes it by: only your bullets count.
    game.ufo = Ufo(WIDTH / 2, UFO_Y, 0.0, 50)
    game.alien_bullets = [Bullet(WIDTH / 2 + 10, UFO_Y + 6,
                                 ALIEN_BULLET_SPEED, False)]
    game.check_collisions()
    assert game.ufo is not None, "enemy fire downed the saucer"


def check_powerups() -> None:
    """Capsules drop occasionally, fall, and hand over their boost on catch."""
    game = Game(seed=41)
    game.start()
    assert game.powerups == []

    # Drops are occasional: some kills leave one, most do not, and repair
    # never drops while every bunker is whole.
    game.rng.seed(7)
    drops = 0
    for _ in range(600):
        before = len(game.powerups)
        game.maybe_drop_powerup(WIDTH / 2, 200)
        drops += len(game.powerups) - before
    assert 0 < drops < 600, f"{drops} drops in 600 kills"
    assert all(p.kind != "repair" for p in game.powerups), (
        "repair capsule dropped with the bunkers intact")

    # Catching a capsule applies it; missing one drops off the floor.
    game.powerups = []
    game.player.x = WIDTH / 2 - PLAYER_W / 2
    game.player.rapid = 0.0
    game.spawn_powerup("rapid", game.player.center_x, game.player.y)
    game.update_powerups(1 / 60)
    assert game.powerups == [], "capsule was not collected"
    assert game.player.rapid == POWERUP_RAPID_TIME

    game.powerups = [PowerUp("triple", 400, FLOOR_Y - POWERUP_SIZE - 1)]
    game.update_powerups(0.5)
    assert game.powerups == [], "capsule outlived the floor"

    # Shooting a capsule also collects it, and consumes the bullet.
    game.player.triple = 0.0
    game.powerups = [PowerUp("triple", 400, 300)]
    game.player_bullets = [Bullet(405, 305, -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert game.powerups == [], "shot capsule survived"
    assert game.player_bullets == [], "shot capsule did not eat the bullet"
    assert game.player.triple == POWERUP_TRIPLE_TIME

    # Rapid fire shortens the cooldown.
    game.player.rapid = 5.0
    game.player.triple = 0.0
    game.player.cooldown = 0.0
    game.player_bullets.clear()
    game.update_player(0, 0, True)
    assert game.player.cooldown == PLAYER_FIRE_COOLDOWN * POWERUP_RAPID_SCALE

    # Triple shot fires three parallel bullets and counts every one as a shot.
    game.player.rapid = 0.0
    game.player.triple = 5.0
    game.player.cooldown = 0.0
    game.player_bullets.clear()
    game.shots_fired = 0
    game.update_player(0, 0, True)
    xs = sorted(bullet.x for bullet in game.player_bullets)
    assert len(xs) == 3, f"triple shot fired {len(xs)} bullets"
    assert xs[1] - xs[0] == 10 and xs[2] - xs[1] == 10
    assert game.shots_fired == 3

    # Timers run down on their own.
    game.update_player(1.0, 0, False)
    assert 3.9 < game.player.triple < 4.1

    # Repair rebuilds a wrecked bunker and counts the cells as deployed.
    game.shields = game.make_shields()
    game.bunker_cells_total = sum(s.alive_cells() for s in game.shields)
    bunker = game.shields[0]
    for row in range(2, 8):
        for col in range(4, 12):
            bunker.damage(row, col, radius=0.0)
    assert bunker.alive_cells() < bunker.intact, "test bunker survived damage"
    deployed = game.bunker_cells_total
    game.apply_powerup(PowerUp("repair", 100, 100))
    assert bunker.alive_cells() == bunker.intact, "bunker was not repaired"
    assert game.bunker_cells_total > deployed


def check_boss(leaderboard: Leaderboard | None = None) -> None:
    """Every fifth wave fields one wide boss instead of a formation."""
    game = Game(seed=51, leaderboard=leaderboard)
    game.start()
    assert game.wave == 1 and game.boss is None
    assert len(game.alive_aliens()) == COLS * ROWS

    # Wave 5 replaces the 32 aliens with a single machine.
    game.wave = 5
    game.spawn_wave()
    boss = game.boss
    assert boss is not None, "wave 5 did not spawn a boss"
    assert game.alive_aliens() == [], "boss wave kept the formation"
    assert boss.max_hp == BOSS_HP_BASE
    assert boss.points == BOSS_SCORE_BASE
    assert boss.y == -BOSS_H, "boss did not start above the arena"
    assert game.boss_entry == BOSS_ENTRY_TIME
    assert game.boss_ghost_hp == boss.max_hp
    game.draw(game.canvas)      # entrance frame paints without the bar

    # Later bosses are tougher and worth more; ordinary waves recovered.
    game.wave = 10
    game.spawn_wave()
    assert game.boss is not None and game.boss.max_hp > boss.max_hp
    assert game.boss.points > boss.points
    game.wave = 6
    game.spawn_wave()
    assert game.boss is None and len(game.alive_aliens()) == COLS * ROWS

    # It slides into place, and cannot fire before it arrives.
    game.wave = 5
    game.spawn_wave()
    boss = game.boss
    game.alien_bullets.clear()
    game.boss_volley = 0.0
    game.update_boss(BOSS_ENTRY_TIME / 2)
    assert 0 < game.boss_entry < BOSS_ENTRY_TIME
    assert -BOSS_H < boss.y < BOSS_Y, "boss jumped instead of sliding"
    assert not game.alien_bullets, "boss fired during its entrance"
    start_hp = boss.hp
    game.player_bullets = [Bullet(boss.x + 10, boss.y + 10,
                                  -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert boss.hp == start_hp, "boss was damageable during its entrance"
    assert game.player_bullets, "bullet vanished on the entering boss"
    game.player_bullets.clear()
    game.update_boss(BOSS_ENTRY_TIME)
    assert game.boss_entry == 0.0 and boss.y == BOSS_Y

    # It hovers inside the arena and never marches like the formation.
    xs = []
    start_y = boss.y
    for _ in range(240):
        game.update_boss(1 / 60)
        xs.append(boss.x)
    assert max(xs) - min(xs) > 10, "boss never swayed"
    assert min(xs) >= LEFT_WALL and max(xs) + BOSS_W <= RIGHT_WALL
    expected_drop = game.boss_descent_speed() * 4.0
    assert boss.y > start_y, "boss never descended"
    assert abs((boss.y - start_y) - expected_drop) < 1.0, (
        "boss descent did not match the formation pace")

    # Volleys cycle a fan, an aimed triple and a rain of shots.
    game.boss_volley_index = 0
    game.alien_bullets.clear()
    game.player.x = LEFT_WALL + 4
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 5, "fan volley lost shots"
    game.alien_bullets.clear()
    game.fire_boss_volley()
    aimed = list(game.alien_bullets)
    assert len(aimed) == 3, "aimed volley lost shots"
    assert all(bullet.vx < 0 for bullet in aimed), (
        "aimed volley did not lean toward a ship on the left")
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 6, "rain volley lost shots"

    # Crossing half health opens the overdrive phase and the ghost bar lags
    # a beat behind the real one as it drains.
    game.alien_bullets.clear()
    boss.hp = boss.max_hp // 2 + 1
    game.boss_raged = False
    game.boss_ghost_hp = boss.hp
    game.shake_energy = 0.0
    game.popups = []
    game.damage_boss()
    assert game.boss_raged, "half health did not trigger overdrive"
    assert game.shake_energy == SHAKE_BOSS_RAGE
    assert any(p[2] == "OVERDRIVE" for p in game.popups)
    assert game.boss_ghost_hp == boss.hp + 1
    game.draw(game.canvas)      # enraged palette, nameplate and ghost bar
    damaged = boss.hp
    game.update_boss(0.01)
    assert damaged < game.boss_ghost_hp < damaged + 1, (
        "ghost health did not drain smoothly")
    game.update_boss(5.0)
    assert game.boss_ghost_hp == boss.hp, "ghost health never caught up"

    # Damage ticks down, then the kill pays out and clears the screen.
    game.alien_bullets = [Bullet(100, 300, 200, False)]
    game.score = 0
    game.shots_hit = 0
    start_hp = boss.hp
    game.damage_boss()
    assert boss.hp == start_hp - 1 and game.shots_hit == 1
    assert game.boss_flash > 0, "hit did not flash the boss"
    boss.hp = 1
    game.damage_boss()
    assert game.boss is None, "boss survived its last hit"
    assert game.score == boss.points
    assert game.alien_bullets == [], "boss bullets survived the kill"
    assert game.victory_timer > 0, "no pause for the explosion"
    assert game.powerups, "boss kill dropped no capsule"

    # After the victory pause the next wave rolls in.
    game.player.invulnerable = 999.0
    for _ in range(120):
        game.update(1 / 60)
        if game.wave == 6:
            break
    assert game.wave == 6, "wave did not advance after the boss died"
    assert game.boss is None and game.alive_aliens()
    assert game.powerups, "the reward capsule died with the wave change"


def check_boss_hazards(leaderboard: Leaderboard | None = None) -> None:
    """Boss fights summon kamikazes and phase bunkers without repairing them."""
    game = Game(seed=81, leaderboard=leaderboard)
    game.start()
    game.wave = 5
    game.spawn_wave()
    game.update_boss(BOSS_ENTRY_TIME)
    assert game.boss is not None and game.boss_entry == 0.0
    assert game.shields_active

    # Pre-damage a bunker, phase all of them out, and verify bullets pass
    # through while every cell survives the round trip.
    shield = game.shields[0]
    shield.damage(6, 11)
    damaged = shield.alive_cells()
    assert damaged < shield.intact, "test did not damage the bunker"
    snapped = [bytes(row) for row in shield.cells]
    game.shield_blink_wait = 0.0
    game.update_shields(1 / 60)
    assert not game.shields_active, "bunkers did not phase out"
    game.draw(game.canvas)
    bullet = Bullet(shield.x + 10, shield.y + 10,
                    ALIEN_BULLET_SPEED, False)
    assert not game.damage_shield(bullet.sweep_rect(), bullet.vy), (
        "a phased bunker blocked a bullet")
    assert [bytes(row) for row in shield.cells] == snapped, (
        "a phased bunker took damage")
    intruder = Alien(0, 0, shield.x, shield.y, diving=True,
                     vy=DIVE_START_VY)
    game.aliens = [intruder]
    game.check_collisions()
    assert [bytes(row) for row in shield.cells] == snapped, (
        "a phased bunker was chewed by a diver")
    game.aliens = []
    game.update_shields(SHIELD_BLINK_TIME + 0.001)
    assert game.shields_active, "bunkers never returned"
    assert shield.alive_cells() == damaged, "blinking repaired the bunker"

    # Boss groups use the same 1..5 range, from random points in the upper
    # arena, and all of them attack together.
    sizes = set()
    for _ in range(80):
        game.aliens = []
        game.start_boss_dive()
        sizes.add(len(game.aliens))
        for alien in game.aliens:
            assert LEFT_WALL <= alien.x <= RIGHT_WALL - ALIEN_W
            assert BOSS_Y + BOSS_H < alien.y < SHIELD_Y
            assert alien.diving and alien.vy == DIVE_START_VY
    assert sizes == set(range(1, DIVE_MAX_GROUP + 1)), (
        f"boss dive groups were {sorted(sizes)}")
    game.rings.clear()
    game.flashes.clear()
    game.debris.clear()

    game.aliens = []
    game.dive_timer = 0.0
    game.update_divers(1 / 60)
    summoned = [a for a in game.aliens if a.alive and a.diving]
    assert 1 <= len(summoned) <= DIVE_MAX_GROUP
    positions = [(a.x, a.y) for a in summoned]
    game.update_divers(1 / 60)
    for alien, (x, y) in zip(summoned, positions):
        assert (alien.x, alien.y) != (x, y), "summoned kamikaze did not move"

    # Killing the boss clears its summons and restores the bunkers.
    boss = game.boss
    assert boss is not None
    boss.hp = 1
    game.damage_boss()
    assert game.boss is None
    assert game.shields_active, "boss death left the bunkers phased out"
    assert not any(a.alive for a in game.aliens), "summons survived the boss"

    # A boss that reaches the landing line ends the run like the fleet.
    game.wave = 5
    game.spawn_wave()
    game.update_boss(BOSS_ENTRY_TIME)
    boss = game.boss
    assert boss is not None
    boss.y = LANDING_Y - BOSS_H - 1
    game.boss_volley = 999.0
    game.alien_bullets.clear()
    game.update_boss(1.0)
    assert boss.y == LANDING_Y - BOSS_H, "boss did not clamp at the landing line"
    game.update(1 / 60)
    assert game.state == "gameover", (
        "boss at the landing line did not end the run")


def check_boss_variety() -> None:
    """Three capital ships rotate, each with modules and its own volleys."""
    game = Game(seed=121)
    game.start()
    assert game.boss_kind_for(5) == "sentinel"
    assert game.boss_kind_for(10) == "hive"
    assert game.boss_kind_for(15) == "dreadnought"
    assert game.boss_kind_for(20) == "sentinel"

    layouts = (
        (5, "sentinel", "gun", 2),
        (10, "hive", "sac", 3),
        (15, "dreadnought", "cannon", 2),
    )
    for wave, kind, module_kind, count in layouts:
        game.wave = wave
        game.spawn_wave()
        boss = game.boss
        assert boss is not None and boss.kind == kind
        assert len(boss.modules) == count
        assert all(m.kind == module_kind and m.alive
                   for m in boss.modules)
        tier = wave // BOSS_EVERY
        assert all(m.max_hp == BOSS_MODULE_HP[module_kind] + tier - 1
                   for m in boss.modules)
        game.begin_wave_intro(cleared=False)
        assert BOSS_LABELS[kind] in game.wave_intro_subtitle
        assert game.wave_intro_detail
        game.update_boss(BOSS_ENTRY_TIME)
        game.draw(game.canvas)

        # Modules follow the hull as it sways.
        module = boss.modules[0]
        before = module.rect_at(boss)
        boss.x += 10
        after = module.rect_at(boss)
        assert after.x == before.x + 10
        boss.x -= 10

    # A module absorbs the hit before the hull and pays when destroyed.
    game.wave = 5
    game.spawn_wave()
    game.update_boss(BOSS_ENTRY_TIME)
    boss = game.boss
    module = boss.modules[0]
    rect = module.rect_at(boss)
    game.player_bullets = [Bullet(rect.centerx, rect.centery,
                                  -PLAYER_BULLET_SPEED, True)]
    game.score = 0
    game.shots_hit = 0
    hull_hp = boss.hp
    game.check_collisions()
    assert module.hp == module.max_hp - 1
    assert boss.hp == hull_hp, "module hit damaged the hull"
    assert game.shots_hit == 1
    module.hp = 1
    rect = module.rect_at(boss)
    game.player_bullets = [Bullet(rect.centerx, rect.centery,
                                  -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert not module.alive and game.score == module.points
    assert any(p[2] == f"+{module.points}" for p in game.popups)
    hull_hp = boss.hp
    game.player_bullets = [Bullet(boss.x + BOSS_W / 2,
                                  boss.y + BOSS_H / 2,
                                  -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert boss.hp == hull_hp - 1, "hull stopped taking damage"

    # Sentinel volleys weaken as its gun pods die.
    game.wave = 5
    game.spawn_wave()
    game.update_boss(BOSS_ENTRY_TIME)
    boss = game.boss
    game.player.x = LEFT_WALL + 4
    game.boss_volley_index = 0
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 5
    game.alien_bullets.clear()
    game.fire_boss_volley()
    aimed = list(game.alien_bullets)
    assert len(aimed) == 3 and all(b.vx < 0 for b in aimed)
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 6
    for pod in boss.modules:
        pod.alive = False
    game.boss_volley_index = 0
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 3
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 1
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 2

    # Hive: sac bursts, spore rain, aimed pair, and sac-fed kamikazes.
    game.wave = 10
    game.spawn_wave()
    game.update_boss(BOSS_ENTRY_TIME)
    boss = game.boss
    game.boss_volley_index = 0
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 3
    assert all(b.kind == "hive" for b in game.alien_bullets)
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 6
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 2
    assert all(b.kind == "hive" for b in game.alien_bullets)
    game.aliens = []
    game.start_boss_dive()
    assert 1 <= len(game.aliens) <= DIVE_MAX_GROUP
    assert all(a.y > boss.y + BOSS_H for a in game.aliens)
    for sac in boss.modules:
        sac.alive = False
    game.aliens = []
    game.start_boss_dive()
    assert game.aliens == [], "destroyed sacs still summoned kamikazes"

    # Dreadnought: broadside, heavy rail shots, and a gated bullet wall.
    game.wave = 15
    game.spawn_wave()
    game.update_boss(BOSS_ENTRY_TIME)
    boss = game.boss
    game.boss_volley_index = 0
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 6
    game.alien_bullets.clear()
    game.fire_boss_volley()
    rails = [b for b in game.alien_bullets if b.kind == "heavy"]
    assert len(rails) == 2
    assert all(b.width == 8 and b.height == 18 for b in rails)
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 8
    for cannon in boss.modules:
        cannon.alive = False
    game.boss_volley_index = 1
    game.alien_bullets.clear()
    game.fire_boss_volley()
    assert len(game.alien_bullets) == 1
    assert game.alien_bullets[0].kind == "heavy"


def check_dash() -> None:
    """A double-tap bursts the ship, clamps at the walls and cools down."""
    game = Game(seed=61)
    game.start()
    player = game.player
    assert player.dash_cooldown == 0.0

    assert not game.tap(1, 100.0), "a single tap dashed"
    assert game.tap(1, 100.0 + DASH_TAP_WINDOW / 2), "double tap did not dash"
    assert player.dash_time > 0 and player.dash_cooldown > 0
    assert player.dash_grace == DASH_TIME + DASH_END_GRACE
    assert player.dash_dir == 1
    game.draw(game.canvas)      # the shield must paint without raising

    # The burst wins over held movement.
    start_x = player.x
    game.update_player(1 / 60, -1, False)
    assert player.x > start_x + DASH_SPEED / 120, "dash did not move the ship"

    # It clamps at the wall instead of overshooting.
    player.x = RIGHT_WALL - PLAYER_W - 2
    player.dash_time = DASH_TIME
    player.dash_dir = 1
    game.update_player(0.5, 0, False)
    assert player.x == RIGHT_WALL - PLAYER_W

    # Cooling down blocks another burst; it comes back afterwards.
    player.dash_cooldown = DASH_COOLDOWN
    assert not game.dash(-1), "dashed while cooling down"
    player.dash_cooldown = 0.0
    assert game.dash(-1), "dash never came back"

    # Taps further apart than the window are not a double-tap.
    player.dash_cooldown = 0.0
    player.dash_time = 0.0
    assert not game.tap(-1, 200.0)
    assert not game.tap(-1, 200.0 + DASH_TAP_WINDOW + 0.01)

    # The burst is invulnerable: bullets pass through it.
    player.dash_time = DASH_TIME
    player.dash_dir = 1
    player.invulnerable = 0.0
    lives = game.lives
    game.alien_bullets = [Bullet(player.center_x, player.y,
                                 ALIEN_BULLET_SPEED, False)]
    game.check_collisions()
    assert game.lives == lives, "dashed through a bullet and died"
    assert game.alien_bullets, "the dash swallowed the bullet"

    # The post-burst grace covers the endpoint frame: a bullet already inside
    # the ship when dash_time reaches zero must not kill it.
    player.dash_time = 0.0
    player.dash_grace = DASH_END_GRACE
    game.alien_bullets = [Bullet(player.center_x, player.y,
                                 ALIEN_BULLET_SPEED, False)]
    game.check_collisions()
    assert game.lives == lives, "dash endpoint shot clipped the ship"
    assert game.alien_bullets, "endpoint grace swallowed the bullet"
    player.dash_grace = 0.0

    # Dashing through a badge destroys it without costing a life.
    badge = Drifter(pygame.Surface((DRIFTER_SIZE, DRIFTER_SIZE)),
                    [(255, 0, 0)], player.x, player.y, 0, 0)
    game.drifters = [badge]
    player.dash_time = DASH_TIME
    game.check_drifter_collisions(badge)
    assert game.drifters == [], "badge survived a dash-through"
    assert game.lives == lives, "dash-through killed the ship"

    # Once the burst ends, contact hurts again.
    player.dash_time = 0.0
    game.alien_bullets = [Bullet(player.center_x, player.y,
                                 ALIEN_BULLET_SPEED, False)]
    game.check_collisions()
    assert game.lives == lives - 1, "i-frames outlived the dash"

    # And it is only available during active play.
    game.state = "paused"
    assert not game.dash(1)
    game.state = "playing"


def check_divers() -> None:
    """An occasional alien peels off the formation and dives at the ship."""
    game = Game(seed=71)
    game.start()
    assert not any(alien.diving for alien in game.aliens)
    assert game.dive_timer > 0

    # The timer launches exactly one diver, out of the formation.
    game.dive_timer = 0.0
    game.update_divers(0.0)
    divers = [alien for alien in game.aliens if alien.diving]
    assert len(divers) == 1, f"{len(divers)} divers launched"
    diver = divers[0]
    assert diver not in game.formation_aliens()
    assert diver.vy >= DIVE_START_VY

    # The formation march must leave it behind.
    x, y = diver.x, diver.y
    game.update_aliens(1 / 60)
    assert (diver.x, diver.y) == (x, y), "formation march moved a diver"

    # It trails sparks, and the plume paints without raising.
    before = len(game.debris)
    for _ in range(10):
        game.update_divers(1 / 60)
    assert len(game.debris) > before, "diving alien left no flame trail"
    game.draw(game.canvas)

    # It descends and steers toward the ship.
    game.player.x = LEFT_WALL
    diver.x = RIGHT_WALL - ALIEN_W
    diver.vx = 0.0
    for _ in range(30):
        game.update_divers(1 / 60)
    assert diver.y > y, "diver did not descend"
    assert diver.x < RIGHT_WALL - ALIEN_W, "diver did not steer left"

    # Leaving the arena removes it without costing a life.
    lives = game.lives
    diver.y = FLOOR_Y - 1
    diver.vy = DIVE_MAX_VY
    game.update_divers(0.1)
    assert not diver.alive and game.lives == lives

    # Reaching the ship costs a life.
    game = Game(seed=71)
    game.start()
    game.player.invulnerable = 0.0
    lives = game.lives
    victim = game.aliens[0]
    victim.diving = True
    victim.x, victim.y = game.player.x, game.player.y
    game.update_divers(1 / 60)
    assert not victim.alive and game.lives == lives - 1

    # ...unless the ship is mid-dash, which kills the diver instead.
    game = Game(seed=71)
    game.start()
    lives = game.lives
    victim = game.aliens[0]
    victim.diving = True
    victim.x, victim.y = game.player.x, game.player.y
    game.player.dash_time = DASH_TIME
    game.update_divers(1 / 60)
    assert not victim.alive and game.lives == lives

    # Divers are still worth their row's points when shot.
    game = Game(seed=71)
    game.start()
    target = game.aliens[0]
    target.diving = True
    target.x, target.y = 400, 300
    game.player_bullets = [Bullet(405, 305, -PLAYER_BULLET_SPEED, True)]
    game.check_collisions()
    assert not target.alive, "diver was not shootable"
    assert game.score == ROW_POINTS[target.row]

    # Group size grows with the wave: one in wave 1, an extra equal-chance
    # option per wave up to five simultaneous kamikazes from wave 5 on.
    game = Game(seed=72)
    game.start()
    for wave, upper in ((1, 1), (2, 2), (3, 3), (4, 4),
                        (5, DIVE_MAX_GROUP), (12, DIVE_MAX_GROUP)):
        game.wave = wave
        sizes = set()
        for _ in range(80):
            for alien in game.aliens:
                alien.alive = True
                alien.diving = False
            game.start_dive()
            launched = [a for a in game.aliens if a.diving]
            assert all(a.vy == DIVE_START_VY for a in launched), (
                "a group member did not start its dive")
            sizes.add(len(launched))
        assert sizes == set(range(1, upper + 1)), (
            f"wave {wave} launched group sizes {sorted(sizes)}")

    # Classic mode has no dive-bombers: neither the timer nor a direct call
    # may peel an alien out of the formation.
    classic = Game(seed=73, mode="classic")
    classic.start()
    classic.dive_timer = 0.0
    classic.start_dive()
    classic.update_divers(0.0)
    for _ in range(240):
        classic.update_divers(1 / 60)
    assert not any(alien.diving for alien in classic.aliens), (
        "Classic mode launched a dive-bomber")


def check_feedback() -> None:
    """Shake fires on all three triggers and settles; points pop and rise."""
    game = Game(seed=21)
    game.start()
    assert game.shake_energy == 0.0, "a fresh run must not shake"
    assert game.shake_offset() == (0, 0), "a fresh run must not be offset"

    # Losing a life jolts the screen; the offset stays bounded by SHAKE_MAX.
    game.lives = 3
    game.player_hit()
    assert game.shake_energy == SHAKE_LIFE_LOST
    dx, dy = game.shake_offset()
    assert abs(dx) <= SHAKE_MAX and abs(dy) <= SHAKE_MAX
    for _ in range(120):
        game.update_feedback(1 / 60)
    assert game.shake_energy == 0.0, "shake never settled"
    assert game.shake_offset() == (0, 0)

    # Shooting a badge shakes, but less than losing a life or beating the board.
    assert SHAKE_DRIFTER < SHAKE_UFO < SHAKE_LIFE_LOST < SHAKE_RECORD
    game.shake_energy = 0.0
    badge = Drifter(pygame.Surface((DRIFTER_SIZE, DRIFTER_SIZE)),
                    [(255, 60, 90)], 400, 300, 0, 0)
    game.drifters = [badge]
    game.destroy_drifter(badge)
    assert game.shake_energy == SHAKE_DRIFTER
    assert game.shake_offset() != (0, 0), "badge kill does not move the view"

    # The record blast is the big one, and stacked hits are capped.
    game.shake_energy = 0.0
    game.record_to_beat = 1
    game.record_beaten = False
    game.score = 2
    game.maybe_celebrate_record()
    assert game.shake_energy == SHAKE_RECORD
    game.add_shake(SHAKE_RECORD * 10)
    assert game.shake_energy == SHAKE_MAX, "shake stacked past the cap"

    # A kill spawns a rising, fading number and it is cleaned up.
    game = Game(seed=21)
    game.start()
    game.popups = []
    game.score = 0
    target = game.aliens[0]
    game.player_bullets.append(
        Bullet(target.x + ALIEN_W / 2, target.y + ALIEN_H / 2,
               -PLAYER_BULLET_SPEED, True))
    game.check_collisions()
    assert not target.alive, "test bullet missed the alien"
    assert len(game.popups) == 1, "kill did not pop up a score"
    popup = game.popups[0]
    assert popup[2] == f"+{ROW_POINTS[0]}"
    top = popup[1]
    game.update_feedback(1 / 60)
    assert popup[1] < top, "score popup did not rise"
    game.update_feedback(popup[4] + 0.01)
    assert not game.popups, "score popup never expired"

    # Every wave gets its own fleet silhouette, never repeating a feature on
    # the next wave, and the same wave always looks the same.
    looks = [alien_look(wave) for wave in range(1, 10)]
    assert alien_look(3) == alien_look(3), "wave look is not deterministic"
    for before, after in zip(looks, looks[1:]):
        assert before.antenna != after.antenna, "headgear repeated next wave"
        assert before.eyes != after.eyes, "eyes repeated next wave"
        assert before.legs != after.legs, "legs repeated next wave"


def check_leaderboard() -> None:
    """The table keeps the best 100, sorts correctly, and survives reloads."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "leaderboard.json"
        board = Leaderboard(path)
        assert board.entries == [], "new leaderboard should be empty"

        for i in range(LEADERBOARD_SIZE + 12):
            board.add({
                "score": (i * 137) % 100000,
                "wave": 1 + i % 9,
                "avatars": i % 4,
                "bunker": (i * 1.7) % 100,
                "accuracy": (i * 3.1) % 100,
            })
        assert len(board.entries) == LEADERBOARD_SIZE, (
            f"kept {len(board.entries)} entries, expected {LEADERBOARD_SIZE}")
        assert board.entries == sorted(board.entries, key=_score_order), (
            "leaderboard is not sorted")
        for entry in board.entries:
            name = entry["name"]
            assert (isinstance(name, str) and name and name.isupper()
                    and " " not in name and len(name) <= 12), f"bad name {name!r}"
        assert len({entry["name"] for entry in board.entries}) == LEADERBOARD_SIZE, (
            "handles should be unique while the name pool lasts")
        assert Leaderboard(path).entries == board.entries, (
            "leaderboard did not survive a reload")

        rank = board.add({"score": 10 ** 6, "wave": 7, "avatars": 9,
                          "bunker": 42.5, "accuracy": 88.8, "grade": "A"})
        assert rank == 1, f"top score ranked {rank}"
        assert board.entries[0]["grade"] == "A"
        assert Leaderboard(path).entries[0]["grade"] == "A", (
            "grade did not survive a reload")
        assert len(board.entries) == LEADERBOARD_SIZE

        # Higher waves win score ties, then better accuracy.
        ties = Leaderboard(Path(tmp) / "ties.json")
        ties.add({"score": 70, "wave": 2, "avatars": 0,
                  "bunker": 0, "accuracy": 10})
        ties.add({"score": 70, "wave": 5, "avatars": 0,
                  "bunker": 0, "accuracy": 10})
        ties.add({"score": 70, "wave": 5, "avatars": 0,
                  "bunker": 0, "accuracy": 80})
        assert [e["wave"] for e in ties.entries] == [5, 5, 2]
        assert ties.entries[0]["accuracy"] == 80

        # A corrupt or partial file is ignored instead of crashing the game.
        path.write_text("{not json", encoding="utf-8")
        assert Leaderboard(path).entries == []
        path.write_text(json.dumps([
            {"score": "nope"},
            {"name": "Runner_12345", "score": 99999, "wave": 3,
             "avatars": 1, "bunker": 1.0, "accuracy": 1.0},
            {"score": 10, "wave": "4", "avatars": 2,
             "bunker": 12.5, "accuracy": 33.3},
        ]), encoding="utf-8")
        loaded = Leaderboard(path).entries
        # Bad rows drop out, a stored handle is sanitised, and an old
        # nameless row is given one that is written back for next time.
        assert len(loaded) == 2, f"loaded {len(loaded)} rows"
        assert loaded[0]["score"] == 99999
        assert loaded[0]["name"] == "RUNNER12345"
        assert loaded[0]["grade"] == ""
        assert loaded[1]["name"] and " " not in str(loaded[1]["name"])
        assert loaded[1]["grade"] == ""
        assert Leaderboard(path).entries == loaded, (
            "generated handle did not persist")

        # Erasing the board empties it in memory and on disk.
        assert board.clear() == LEADERBOARD_SIZE
        assert board.entries == [] and board.best == 0
        assert Leaderboard(path).entries == []
        assert board.clear() == 0, "clearing an empty board should be a no-op"


def check_modes() -> None:
    """Only Standard and Classic play; Daily is a mixed today-only view."""
    import tempfile

    def entry(score: int, wave: int = 1,
              mode: str | None = None) -> dict[str, float | str]:
        row: dict[str, float | str] = {
            "score": score, "wave": wave, "avatars": 0,
            "bunker": 0.0, "accuracy": 0.0,
        }
        if mode:
            row["mode"] = mode
        return row

    with tempfile.TemporaryDirectory(prefix="si_modes_") as tmp:
        path = Path(tmp) / "modes.json"
        board = Leaderboard(path)
        board.add(entry(100))
        board.set_board("classic")
        board.add(entry(200, 2))
        board.set_board("daily", today_key())
        board.add(entry(300, 3, "classic"))
        assert board.best == 300
        assert Leaderboard(path).best == 100
        assert Leaderboard(path, board="classic").best == 200
        assert Leaderboard(path, board="daily").best == 300
        assert board.entries_for("standard")[0]["score"] == 100
        assert board.entries_for("classic")[0]["score"] == 200
        daily_rows = board.entries_for("daily", today_key())
        assert daily_rows[0]["score"] == 300
        assert daily_rows[0]["mode"] == "classic"
        assert Leaderboard(path, board="daily").entries[0]["mode"] == "classic"

        assert board.clear_board("classic") == 1
        assert board.entries_for("classic") == []
        assert Leaderboard(path).best == 100
        assert Leaderboard(path, board="daily").best == 300

        # Finished runs post to their mode board and today's mixed board.
        record = Leaderboard(Path(tmp) / "record.json")
        assert record.record("standard", entry(100)) == (1, 1)
        assert record.record("classic", entry(200, 2)) == (1, 1)
        assert record.record("standard", entry(300, 3)) == (1, 1)
        assert [row["score"] for row in record.entries_for("standard")] == [
            300, 100]
        assert [row["score"] for row in record.entries_for("classic")] == [200]
        mixed = record.entries_for("daily", today_key())
        assert [row["score"] for row in mixed] == [300, 200, 100]
        assert [row["mode"] for row in mixed] == [
            "standard", "classic", "standard"]

        # The mode boards cut at 100; the Daily board keeps the run anyway.
        cutoff = Leaderboard(Path(tmp) / "cutoff.json")
        for i in range(LEADERBOARD_SIZE):
            cutoff.record("standard", entry(1000 + i))
        assert len(cutoff.entries_for("standard")) == LEADERBOARD_SIZE
        mode_rank, daily_rank = cutoff.record("standard", entry(1))
        assert mode_rank is None, "score below the top 100 kept a mode rank"
        assert daily_rank == LEADERBOARD_SIZE + 1
        assert len(cutoff.entries_for("standard")) == LEADERBOARD_SIZE
        assert len(cutoff.entries_for("daily", today_key())) == LEADERBOARD_SIZE + 1

        # A legacy bare-list file migrates into the Standard board.
        legacy = Path(tmp) / "legacy.json"
        legacy.write_text(json.dumps([
            {"name": "OLD", "score": 55, "wave": 2, "avatars": 0,
             "bunker": 1.0, "accuracy": 2.0},
        ]), encoding="utf-8")
        old = Leaderboard(legacy)
        assert old.board == "standard" and old.best == 55
        assert old.entries_for("classic") == []
        assert old.entries_for("daily", today_key()) == []

        # Old Daily-mode rows become Standard-tagged Daily entries.
        old_daily = Path(tmp) / "old_daily.json"
        old_daily.write_text(json.dumps({
            "version": 2,
            "boards": {
                "standard": [], "classic": [],
                "daily": {"2026-12-09": [entry(77)]},
            },
        }), encoding="utf-8")
        migrated = Leaderboard(old_daily)
        migrated_daily = migrated.entries_for("daily", "2026-12-09")
        assert migrated_daily[0]["mode"] == "standard"

        assert MODES == ("standard", "classic")
        assert set(MODES) == set(MODE_LABELS)
        assert set(SCORE_BOARDS) == {"standard", "daily", "classic"}
        fallback = Game(mode="daily")
        assert fallback.mode == "standard"
        fallback.shutdown()

        # Classic gameplay stays stripped down and posts to the Classic board.
        classic = Game(seed=5,
                       leaderboard=Leaderboard(Path(tmp) / "classic.json"),
                       mode="classic")
        classic.start()
        classic.wave = 5
        classic.spawn_wave()
        assert classic.boss is None
        assert classic.wave_script == "" and classic.wave_mutator == ""
        assert len(classic.alive_aliens()) == COLS * ROWS
        assert all(a.role == "grunt" for a in classic.aliens)
        classic.wave_intro_time = 0.0
        classic.update_drifters(100.0)
        assert not classic.drifters
        classic.powerups = []
        for _ in range(50):
            classic.maybe_drop_powerup(400, 300)
        assert not classic.powerups
        assert not classic.tap(1, 100.0)
        assert not classic.tap(1, 100.1)
        target = next(a for a in classic.aliens if a.role == "grunt")
        target.x, target.y = 400, 300
        classic.score = 0
        classic.combo = 0
        classic.combo_time = 0.0
        classic.player_bullets = [Bullet(404, 304,
                                         -PLAYER_BULLET_SPEED, True)]
        classic.check_collisions()
        assert not target.alive
        assert classic.score == ROW_POINTS[target.row]
        assert classic.combo == 0, "classic mode built a kill chain"
        classic.begin_wave_intro(cleared=False)
        assert not classic.wave_intro_boss
        classic.draw(classic.canvas)
        classic.score = 4321
        classic.pending_record = True
        classic.record_score()
        assert classic.leaderboard.board == "classic"
        assert classic.leaderboard.best == 4321
        classic_daily = classic.leaderboard.entries_for("daily", today_key())
        assert classic_daily[0]["mode"] == "classic"
        assert classic_daily[0]["score"] == 4321

        # Changing the next run's mode on the game-over card must not relabel
        # the finished run or open the wrong board.
        assert "CLASSIC" in classic.share_text()
        classic.state = "gameover"
        classic.set_mode("standard")
        assert classic.run_mode == "classic"
        assert "CLASSIC" in classic.share_text()
        classic.show_scores()
        assert classic.scores_board == "classic"

        # The score screen cycles views without changing the active run, and
        # the mixed Daily table paints its STANDARD/CLASSIC tags.
        mode_game = Game(seed=7, leaderboard=record)
        mode_game.show_scores()
        assert mode_game.scores_board == "standard"
        mode_game.draw(mode_game.canvas)
        mode_game.cycle_scores_board(1)
        assert mode_game.scores_board == "daily"
        assert mode_game.scores_daily_key == today_key()
        mode_game.draw(mode_game.canvas)
        mode_game.cycle_scores_board(1)
        assert mode_game.scores_board == "classic"
        mode_game.draw(mode_game.canvas)
        mode_game.cycle_scores_board(1)
        assert mode_game.scores_board == "standard"
        mode_game.close_scores()
        for mode in MODES:
            mode_game.set_mode(mode)
            mode_game.state = "title"
            mode_game.draw(mode_game.canvas)


def check_clear_scores() -> None:
    """Delete arms the erase, a second press commits, a timeout cancels."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="space_invaders_clear_") as tmp:
        board = Leaderboard(Path(tmp) / "board.json")
        board.add({"score": 10, "wave": 1, "avatars": 0,
                   "bunker": 0.0, "accuracy": 0.0})
        game = Game(seed=2, leaderboard=board)
        game.show_scores()

        assert not game.clear_scores(), "first press must only arm"
        assert game.clear_armed and len(board.entries) == 1
        assert game.clear_scores(), "second press did not erase"
        assert not game.clear_armed and board.entries == []
        assert Leaderboard(board.path).entries == [], "erase was not persisted"

        # Past the confirmation window the next press only re-arms.
        board.add({"score": 5, "wave": 1, "avatars": 0,
                   "bunker": 0.0, "accuracy": 0.0})
        game.clear_scores()
        game.clear_hint_until = pygame.time.get_ticks() - 1
        assert not game.clear_scores(), "expired confirmation still erased"
        assert len(board.entries) == 1

        # Leaving the screen cancels a pending erase.
        game.close_scores()
        assert not game.clear_armed


def check_record_celebration() -> None:
    """The board's best is shown live and beaten with one celebration."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="space_invaders_record_") as tmp:
        board = Leaderboard(Path(tmp) / "board.json")
        assert board.best == 0, "empty board should report no best score"

        # An empty board has no record to beat, so nothing may trigger.
        empty = Game(seed=3, leaderboard=board)
        empty.start()
        assert empty.record_to_beat == 0
        empty.score = 500
        empty.maybe_celebrate_record()
        assert not empty.record_beaten
        assert len(empty.alive_aliens()) == 32, "empty board celebrated"

        board.add({"score": 500, "wave": 4, "avatars": 2,
                   "bunker": 20.0, "accuracy": 50.0})
        assert board.best == 500

        game = Game(seed=11, leaderboard=board)
        game.start()
        assert game.story is None
        game.story = object()
        game.start()
        assert game.story is None, "a new run must clear the previous story"
        assert game.record_to_beat == 500 and not game.record_beaten
        if metal is not None and pygame.mixer.get_init():
            assert "record" in game.sounds, "record boom was not pre-rendered"

        before = len(game.alive_aliens())
        debris_before = len(game.debris)
        game.score = 500
        game.maybe_celebrate_record()
        assert not game.record_beaten, "celebrated on a tie"
        assert len(game.alive_aliens()) == before
        assert game.record_banner_time == 0.0, "tie raised the marquee"

        game.score = 501
        game.maybe_celebrate_record()
        popped = before - len(game.alive_aliens())
        assert game.record_beaten, "record was not celebrated"
        assert popped == before // 2, f"expected half the formation, got {popped}"
        assert len(game.debris) > debris_before, "no explosion debris"
        assert game.score == 501, "celebration awarded points"
        assert game.record_banner_time == RECORD_BANNER_TIME, (
            "no marquee for the new record")
        assert game.record_banner_score == 501, "marquee shows the wrong score"
        game.draw(game.canvas)          # the marquee must paint without raising
        game.update_feedback(RECORD_BANNER_TIME + 0.01)
        assert game.record_banner_time == 0.0, "marquee never expired"

        # Play is frozen while the marquee rolls, so nothing can kill you.
        frozen = Game(seed=13)
        frozen.start()
        frozen.player.x = 300
        frozen.record_banner_time = RECORD_BANNER_TIME
        start_x = frozen.player.x
        alien_x = frozen.aliens[0].x
        bullets = len(frozen.player_bullets)
        lives = frozen.lives
        frozen.alien_bullets = [Bullet(frozen.player.center_x,
                                       frozen.player.y,
                                       ALIEN_BULLET_SPEED, False)]
        frozen.update(1 / 60, 1, True)
        assert frozen.player.x == start_x, "the ship moved during the marquee"
        assert frozen.aliens[0].x == alien_x, "the fleet marched during it"
        assert len(frozen.player_bullets) == bullets, "bullets fired during it"
        assert frozen.lives == lives, "a bullet killed the player during it"

        frozen.alien_bullets.clear()
        frozen.update_feedback(RECORD_BANNER_TIME + 0.01)
        frozen.update(1 / 60, 1, False)
        assert frozen.player.x > start_x, "play did not resume after the marquee"

        # The view keeps jolting for as long as the marquee rolls.
        held = Game(seed=17)
        held.start()
        held.record_banner_time = RECORD_BANNER_TIME
        for _ in range(120):
            held.update_feedback(1 / 60)
        assert held.shake_energy >= SHAKE_BANNER, "shake died under the marquee"
        held.update_feedback(RECORD_BANNER_TIME)
        held.update_feedback(1 / 60)
        assert held.record_banner_time == 0.0
        assert held.shake_energy == 0.0, "shake outlived the marquee"

        remaining = len(game.alive_aliens())
        game.maybe_celebrate_record()
        assert len(game.alive_aliens()) == remaining, "celebration repeated"

        # Two survivors: floor division pops one and leaves the wave intact.
        edge = Game(seed=11, leaderboard=board)
        edge.start()
        for alien in edge.alive_aliens()[2:]:
            alien.alive = False
        edge.score = 501
        edge.maybe_celebrate_record()
        assert len(edge.alive_aliens()) == 1, "celebration cleared the wave"


def check_news() -> None:
    """NASA cards parse in page order, follow Next, and advance one round."""
    from news import (
        Listing,
        NewsFeed,
        Story,
        _is_junk,
        page_url,
        parse_listing,
        read_block_attrs,
        summary_from_article,
    )

    page = """
    <main>
      <div class="hds-content-items hds-content-items-list"
           data-post-type="post,nasa-blog" data-post-id="383829"
           data-max-num-pages="4066" data-per-page="25"
           data-current-page="1">
      <div class="hds-content-item">
        <a href="https://www.nasa.gov/story-a/" class="hds-content-item-heading">
          <div class="hds-a11y-heading-22">First &amp; Story</div>
        </a>
        <div class="hds-content-item-readtime label margin-bottom-1">3 min read</div>
        <p class="margin-top-0 margin-bottom-1">A real summary &hellip;</p>
        <div class="display-flex flex-align-center label color-carbon-60">
          <span>Blog</span>
        </div>
        <img src="https://www.nasa.gov/a.jpg?w=300">
      </div>
      <div class="hds-content-item">
        <a href="https://science.nasa.gov/apod/" class="hds-content-item-heading">
          <div class="hds-a11y-heading-22">APOD: Sample</div>
        </a>
        <p class="margin-top-0 margin-bottom-1">APOD Science APOD Today&rsquo;s
          APOD Archive Submissions Index Search Calendar</p>
        <img src="https://assets.science.nasa.gov/b.jpg">
      </div>
      </div>
      <nav class="hds-pagination">
        <a class="next page-numbers" href="#" aria-label="Goto Next Page"
           data-page-number="2">Next</a>
      </nav>
    </main>
    """
    listing = parse_listing(page)
    assert listing.page == 1 and listing.next_page == 2
    assert len(listing.stories) == 2
    first = listing.stories[0]
    assert first.title == "First & Story", first.title
    assert first.summary.startswith("A real summary")
    assert first.image_url.endswith("?w=600"), first.image_url
    assert first.kind == "Blog", first.kind
    assert first.read_time == "3 min read", first.read_time
    assert listing.stories[1].image_url.endswith("?w=600")

    attrs = read_block_attrs(page)
    assert attrs["post-id"] == "383829"
    url = page_url("https://www.nasa.gov/wp-json/nasa-hds/v1/content-lists",
                   attrs, 2)
    assert "pageClicked=2" in url and "postId=383829" in url

    assert _is_junk("APOD Science APOD Today's APOD Archive Submissions "
                    "Index Search Calendar", "APOD")
    assert not _is_junk("Ice near the summit has shrunk to patches.",
                        "The Last Ice on Puncak Jaya")
    assert summary_from_article(
        '<meta property="og:description" '
        'content="A proper NASA summary of the mission and its goals.">'
    ).startswith("A proper NASA summary")
    assert summary_from_article(
        "<p>Explanation: How do stars form? Webb took this detailed image "
        "of a stellar nursery.</p>"
    ).startswith("How do stars form?")

    # One round consumes one story; crossing the last story loads the page
    # the Next button points at.
    a = Story("A", "summary", "link", "")
    b = Story("B", "summary", "link", "")
    feed = NewsFeed()
    feed.stories = [a, b]
    feed.next_page = 2
    feed._loaded = {0: a, 1: b}
    feed.begin_round()
    assert feed.current is a
    assert feed.take() is a
    feed.advance()
    assert feed.index == 1

    feed._next_listing = Listing(2, [Story("C", "summary", "link", "")], 3)
    feed.begin_round()
    assert feed.take() is b
    feed.advance()
    assert feed.page == 2 and feed.index == 0
    assert feed.stories[0].title == "C"

    # The last page of the archive has no Next link: it holds, never wraps.
    end = NewsFeed()
    end.stories = [a]
    end._loaded = {0: a}
    end.begin_round()
    assert end.take() is a
    end.advance()
    assert end.index == 0 and end.stories[0] is a

    # Game-over browsing has its own cursor: cached neighbours are immediate,
    # page crossings follow feed order, and the archive edges stop.
    a = Story("A", "summary", "link", "")
    b = Story("B", "summary", "link", "")
    c = Story("C", "summary", "link", "")
    d = Story("D", "summary", "link", "")
    browse = NewsFeed()
    browse.page = 1
    browse.stories = [a, b, c]
    browse.next_page = 2
    browse._loaded = {0: a, 1: b, 2: c}
    browse.begin_round()
    assert browse.take() is a
    browse.advance()
    feed_index = browse.index
    assert browse.browse(1) is b
    assert browse.take_browse() is b
    assert browse.browse(1) is c
    assert browse.take_browse() is c
    browse._browse_pages[2] = Listing(2, [d], None)
    browse._browse_stories[(2, 0)] = d
    assert browse.browse(1) is d
    assert browse.take_browse() is d
    assert browse.browse(1) is None, "browsing wrapped past the archive"
    assert browse.browse(-1) is c, "browsing did not cross back a page"
    assert browse.take_browse() is c
    assert browse.page == 1 and browse.index == feed_index, (
        "article browsing moved the next-run feed cursor")

    # Uncached neighbours queue one background request at a time.
    pending = NewsFeed()
    pending.page = 1
    pending.stories = [a, b]
    pending._loaded = {0: a}
    pending.begin_round()
    assert pending.take() is a
    pending.advance()
    assert pending.browse(1) is None
    assert pending.browse_loading
    assert pending._browse_request == ("story", 1, 1)
    assert pending.browse(1) is None, "queued a second browse request"
    pending._browse_request = None       # the worker has started
    pending._result = ("story", "browse", 1, 1,
                       Story("B2", "summary", "link", ""))
    pending._collect()
    assert pending.take_browse().title == "B2"
    assert not pending.browse_loading

    crossing = NewsFeed()
    crossing.page = 1
    crossing.stories = [a]
    crossing._loaded = {0: a}
    crossing.next_page = 7
    crossing.begin_round()
    assert crossing.take() is a
    crossing.advance()
    assert crossing.browse(1) is None
    assert crossing._browse_request == ("page", 7, None), (
        "crossing a page did not queue the page fetch")
    crossing._browse_request = None      # the worker has started
    crossing._result = ("page", "browse", 7, Listing(7, [d], None))
    crossing._collect()
    assert crossing._browse_request == ("story", 7, 0), (
        "page arrival did not queue its first story")
    crossing._browse_request = None      # the worker has started
    crossing._result = ("story", "browse", 7, 0,
                        Story("D2", "summary", "link", ""))
    crossing._collect()
    assert crossing.take_browse().title == "D2"
    assert not crossing.browse_loading

    # Game-over delivery prefetches the following story without touching the
    # article browser, and reports when an armed feed is still waiting.
    prefetch = NewsFeed()
    prefetch.page = 1
    prefetch.stories = [a, b]
    prefetch._loaded = {0: a, 1: b}
    prefetch.begin_round()
    assert prefetch.take() is a
    prefetch.advance()
    prefetch.prefetch_next()
    assert prefetch.current is b, "next story was not prefetched"
    assert not prefetch.waiting_for_story
    prefetch._browse_page = 1
    prefetch.clear_browse()
    assert prefetch.current is b and prefetch._browse_page is None, (
        "clearing the article cursor lost the prefetched story")

    waiting = NewsFeed()
    waiting._armed = True
    assert waiting.waiting_for_story, "armed feed did not report waiting"
    waiting._armed = False
    assert not waiting.waiting_for_story


def check_stats() -> None:
    """Hit accuracy and bunker destruction track exactly the requested rules."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        board = Leaderboard(Path(tmp) / "stats.json")
        game = Game(seed=12, leaderboard=board)
        game.start()
        assert game.shots_fired == 0 and game.shots_hit == 0
        assert game.avatars_killed == 0

        # A player bullet that kills an alien counts as a hit.
        target = game.alive_aliens()[0]
        game.player_bullets = [Bullet(target.x + 4, target.y + 4,
                                      -PLAYER_BULLET_SPEED, True)]
        game.shots_fired = 1
        game.check_collisions()
        assert not target.alive, "test bullet missed its alien"
        assert game.shots_hit == 1

        # A player bullet stopped by a bunker is a miss, not a hit.
        shield = game.shields[0]
        game.player_bullets = [Bullet(shield.x + shield.width // 2,
                                      shield.y - 4,
                                      -PLAYER_BULLET_SPEED, True)]
        game.shots_fired += 1
        game.check_collisions()
        assert game.shots_hit == 1, "bunker hit was counted as a target hit"
        assert game.run_stats()["accuracy"] == 50.0

        # Bunker destruction only counts cells wrecked by player bullets.
        before = game.bunker_cells_shot
        cell_row, cell_col = next(
            (r, c) for r in range(shield.rows) for c in range(shield.cols)
            if shield.cells[r][c])
        game.damage_shield(pygame.Rect(shield.x + cell_col * shield.cell,
                                       shield.y + cell_row * shield.cell,
                                       shield.cell, shield.cell),
                           -1, by_player=True)
        assert game.bunker_cells_shot > before
        stats = game.run_stats()
        assert 0.0 < stats["bunker"] <= 100.0

        # Every badge death is counted.
        if game.avatar_tiles:
            image, palette = game.avatar_tiles[0]
            badge = Drifter(image, palette, 300, 300, 0, 0)
            game.drifters = [badge]
            game.destroy_drifter(badge)
            assert game.avatars_killed == 1

        # The finished run is saved once, with the same numbers.
        game.game_over()
        game.record_score()
        assert len(board.entries) == 1
        saved = board.entries[0]
        assert saved["name"] and " " not in str(saved["name"])
        assert saved["avatars"] == game.avatars_killed
        assert saved["accuracy"] == game.run_stats()["accuracy"]
        assert saved["bunker"] == game.run_stats()["bunker"]
        assert saved["grade"] == game.run_grade()
        assert game.last_rank == 1
        game.record_score()
        assert len(board.entries) == 1, "run was recorded twice"

        # A game that ends during update records itself exactly once, and a
        # restart wipes the run statistics.
        auto_board = Leaderboard(Path(tmp) / "auto.json")
        auto = Game(seed=13, leaderboard=auto_board)
        auto.start()
        auto.wave_intro_time = 0.0
        auto.score = 321
        auto.wave = 4
        auto.alive_aliens()[0].y = LANDING_Y
        auto.update(1 / 60)
        assert auto.state == "gameover"
        assert len(auto_board.entries) == 1, "automatic recording failed"
        assert auto_board.entries[0]["score"] == 321
        assert auto.last_rank == 1
        auto.start()
        assert (auto.shots_fired, auto.shots_hit, auto.avatars_killed) == (
            0, 0, 0)

        # Scores screen opens from any state, renders, scrolls and returns.
        view = Game(seed=2, leaderboard=auto_board)
        view.show_scores()
        assert view.state == "scores"
        view.draw(view.canvas)          # empty table must render
        view.scroll_scores(1)
        view.close_scores()
        assert view.state == "title"
        view.start()
        view.show_scores()
        view.scroll_scores(3)
        view.draw(view.canvas)          # populated table must render
        view.close_scores()
        assert view.state == "playing"


def check_cover_scenes() -> None:
    """Every composition paints cleanly, and the robot invasion is wired up."""
    from covers import SCENES, _array_surface, _gradient, _palette, _surface

    # Worker-thread covers must never ask the display for its pixel format.
    assert _surface((4, 4), pygame.SRCALPHA).get_bitsize() == 32
    red = np.zeros((4, 4, 3), dtype=np.uint8)
    red[:, :, 0] = 255
    assert tuple(_array_surface(red).get_at((0, 0)))[:3] == (255, 0, 0)

    names = [name for name, _paint, _weight in SCENES]
    assert len(set(names)) == len(names), "duplicate scene name"
    assert len(names) >= 6, f"only {len(names)} compositions"
    assert "robots" in names, "robot invasion scene is missing"
    for name, paint, weight in SCENES:
        assert weight > 0, f"scene {name} can never be chosen"
        for seed in range(3):
            rng = random.Random(seed * 17 + 3)
            pal = _palette(rng)
            art = _gradient(400, 300, pal["sky_top"], pal["sky_bottom"])
            paint(art, rng, pal)
            assert art.get_size() == (400, 300), f"{name} resized the canvas"


def check_cover_worker() -> None:
    """Cover workers join on shutdown and never restart afterwards."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="si_cover_worker_") as tmp:
        game = Game(seed=91,
                    leaderboard=Leaderboard(Path(tmp) / "a.json"))
        prefetcher = game.cover_prefetcher
        assert prefetcher is not None and prefetcher.thread is not None
        prefetcher.shutdown()
        assert not prefetcher.thread.is_alive(), "cover worker survived join"
        old_thread = prefetcher.thread
        prefetcher.start_next()
        assert prefetcher.thread is old_thread, (
            "prefetcher restarted after shutdown")
        game.shutdown()
        game.shutdown()      # idempotent


def check_music() -> None:
    """The soundtrack must be audible, deterministic per seed, and varied."""
    if metal is None:
        print("music: numpy unavailable, skipping synth checks")
        return

    short = 0.2
    first = metal.compose(seed=42, shorten=short)
    again = metal.compose(seed=42, shorten=short)
    other = metal.compose(seed=43, shorten=short)

    assert first == again, "same seed produced different music"
    assert first != other, "different seeds produced identical music"

    samples = array("h")
    samples.frombytes(first)
    assert len(samples) > 44100, "track is too short"
    assert len(samples) % 2 == 0, "stereo buffer has a half frame"
    peak = max(abs(min(samples)), abs(max(samples)))
    assert peak > 3000, f"track is silent (peak {peak})"

    # The new mix bus is stereo, so the two channels must not be identical.
    left = samples[0::2]
    right = samples[1::2]
    assert left != right, "track is dual-mono, expected stereo"
    stereo = np.frombuffer(first, dtype=np.int16).astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(stereo * stereo)))
    assert 0.02 < rms < 0.45, f"unexpected mastering level (rms {rms:.3f})"
    assert float(np.max(np.abs(stereo))) < 0.99, "track is clipping"

    # Every genre renders, is audible, and sounds different from the rest.
    tracks = {}
    for genre in metal.GENRES:
        data = metal.compose(seed=7, shorten=0.12, genre=genre)
        tracks[genre] = data
        samples = array("h")
        samples.frombytes(data)
        assert len(samples) > 22050, f"{genre} track is too short"
        peak = max(abs(min(samples)), abs(max(samples)))
        assert peak > 3000, f"{genre} track is silent (peak {peak})"
    assert len(set(tracks.values())) == len(tracks), "genres sound identical"

    for previous in metal.GENRES:
        for _ in range(12):
            assert metal.pick_genre(previous, random.Random(3)) != previous


def check_music_player() -> None:
    """Numpad + switches genre, and prepare() is idempotent."""
    import audio

    calls: list[str | None] = []

    class FakeMetal:
        GENRES = ("metal", "jazz", "disco")

        @staticmethod
        def compose(seed, shorten=1.0, genre=None, intensity=0.5):
            calls.append(genre)
            return b"\0\0" * 4410

        @staticmethod
        def pick_genre(previous=None):
            return next(genre for genre in FakeMetal.GENRES
                        if genre != previous)

    real = audio.metal
    audio.metal = FakeMetal
    try:
        player = audio.MusicPlayer(enabled=False)
        player.enabled = True
        player.channels = []
        player.request("jazz")
        assert player.genre == "jazz"
        player.next_track()
        assert player.genre != "jazz", "next song kept the genre"
        if player.thread is not None:
            player.thread.join(2)

        before = calls.count("metal")
        player.prepare("metal")
        player.prepare("metal")
        if player.prepare_thread is not None:
            player.prepare_thread.join(2)
        assert calls.count("metal") == before + 1, (
            "prepare was not idempotent")

        player.request("metal")
        assert player.pending is not None, "prepared track was not consumed"

        # Ducking scales the live level without changing the user's volume.
        player.pending = None
        player.set_duck(0.25)
        player.update(1.0)
        assert player.duck < 0.3, "music did not duck"
        assert player.level < player.volume * 0.3, "ducked level is too loud"
        player.set_duck(1.0)
        player.update(1.0)
        assert player.duck > 0.9, "music did not swell back"

        # A prepare requested while a compose worker is busy waits instead of
        # starting a second CPU-heavy composition thread.
        import threading

        class BlockingMetal(FakeMetal):
            started = threading.Event()
            release = threading.Event()

            @staticmethod
            def compose(seed, shorten=1.0, genre=None, intensity=0.5):
                calls.append(genre)
                BlockingMetal.started.set()
                BlockingMetal.release.wait(2.0)
                return b"\0\0" * 4410

        audio.metal = BlockingMetal
        player = audio.MusicPlayer(enabled=False)
        player.enabled = True
        player.channels = []
        player.request("jazz")
        assert BlockingMetal.started.wait(1.0), "compose worker did not start"
        player.prepare("metal")
        assert player.prepare_thread is None, (
            "prepare started a second worker during compose")
        assert player.want_prepare is not None
        BlockingMetal.release.set()
        if player.thread is not None:
            player.thread.join(2)
        player.pending = None
        player.update(0.0, allow_work=False)
        assert player.prepare_thread is None, (
            "prepare ran while work was disallowed")
        player.update(0.0, allow_work=True)
        assert player.prepare_thread is not None, (
            "deferred prepare never started")
        if player.prepare_thread is not None:
            player.prepare_thread.join(2)
        assert player.prepared is not None, "deferred prepare produced nothing"
    finally:
        audio.metal = real


def check_crt() -> None:
    """The CRT pass is deterministic, sized, and a true no-op when off/0%."""
    from crt import PRESETS, CrtOverlay

    assert tuple(PRESETS) == ("off", "low", "medium", "high")
    try:
        CrtOverlay((64, 48), preset="nope")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown CRT preset was accepted")

    def frame(preset: str, intensity: float = 1.0,
              passes: int = 1) -> tuple:
        surface = pygame.Surface((160, 120))
        surface.fill((40, 70, 110))
        for x in range(0, 160, 7):
            pygame.draw.line(surface, (220, 90, 40), (x, 0), (x, 119))
        overlay = CrtOverlay((160, 120), preset=preset,
                             intensity=intensity, seed=5)
        for step in range(passes):
            overlay.apply_inplace(surface, t=1.25 + step * 0.1)
        return surface.get_size(), pygame.image.tobytes(surface, "RGB")

    off = frame("off")
    medium = frame("medium")
    assert off[0] == medium[0] == (160, 120)
    assert off[1] != medium[1], "medium preset did not change the frame"

    assert frame("medium", intensity=0.0) == off, "zero intensity was not off"
    dim = frame("medium", intensity=0.5)
    assert dim != medium, "intensity did not change the medium preset"
    assert dim != frame("medium", intensity=0.0)

    clamped = CrtOverlay((160, 120), preset="medium", intensity=-5.0)
    assert clamped.intensity == 0.0
    clamped.set_intensity(5.0)
    assert clamped.intensity == 1.0

    reference = pygame.Surface((160, 120))
    reference.fill((40, 70, 110))
    for x in range(0, 160, 7):
        pygame.draw.line(reference, (220, 90, 40), (x, 0), (x, 119))
    before = pygame.image.tobytes(reference, "RGB")
    CrtOverlay((160, 120), preset="off").apply_inplace(reference, t=3.0)
    assert pygame.image.tobytes(reference, "RGB") == before, "off was not a no-op"

    assert frame("medium", passes=2) == frame("medium", passes=2)
    assert frame("high", passes=2) == frame("high", passes=2)
    assert frame("high", passes=2) != frame("medium", passes=2)

    # Region patches get the cheaper tint/band/bloom pass used by the HUD cap.
    patch = pygame.Surface((160, 20))
    patch.fill((40, 70, 110))
    before = pygame.image.tobytes(patch, "RGB")
    CrtOverlay((160, 120), preset="medium", seed=5).apply_patch(
        patch, (0, 0), t=1.25)
    assert pygame.image.tobytes(patch, "RGB") != before, (
        "apply_patch was a no-op for medium")
    untouched = pygame.Surface((160, 20))
    untouched.fill((40, 70, 110))
    before = pygame.image.tobytes(untouched, "RGB")
    CrtOverlay((160, 120), preset="off", seed=5).apply_patch(
        untouched, (0, 0), t=1.25)
    assert pygame.image.tobytes(untouched, "RGB") == before, (
        "apply_patch changed a surface with the filter off")


def check_backgrounds(leaderboard: Leaderboard | None = None) -> None:
    """Each wave gets a different, dim pulp-paperback space painting."""
    first = make_pulp_background(random.Random(10))
    same = make_pulp_background(random.Random(10))
    other = make_pulp_background(random.Random(11))
    assert first.get_size() == (WIDTH, HEIGHT)
    assert (pygame.image.tobytes(first, "RGB")
            == pygame.image.tobytes(same, "RGB"))
    assert (pygame.image.tobytes(first, "RGB")
            != pygame.image.tobytes(other, "RGB"))
    alpha = first.get_alpha()
    assert alpha is not None and 0 < alpha < 160, f"backdrop alpha {alpha}"

    game = Game(seed=77, leaderboard=leaderboard)
    game.await_cover()
    before_art = pygame.image.tobytes(game.pulp_bg, "RGB")
    before_genre = game.music_genre
    upcoming = game.next_music_genre
    game.next_wave()
    # Covers are rendered asynchronously; wait for the worker so the test can
    # verify the artwork actually changed.
    game.await_cover()
    assert pygame.image.tobytes(game.pulp_bg, "RGB") != before_art, (
        "backdrop did not change with the wave")
    if metal is not None:
        assert upcoming is not None
        assert game.music_genre == upcoming, (
            "next_wave did not use the pre-picked genre")
        assert game.music_genre != before_genre, "wave reused the same genre"

    # The bag must use every genre before any of them comes back around.
    game = Game(seed=1, leaderboard=leaderboard)
    seen = [game.music_genre]
    for _ in range(len(metal.GENRES) - 1 if metal else 0):
        game.next_wave()
        seen.append(game.music_genre)
    if metal is not None:
        assert len(set(seen)) == len(metal.GENRES), (
            f"genre bag repeated early: {seen}")


def check_scaling(game: Game) -> None:
    """The canvas must letterbox into arbitrary window/fullscreen sizes."""
    for size in ((1920, 1080), (1280, 1024), (800, 600), (640, 480), (2560, 1440)):
        screen = pygame.display.set_mode(size)
        game.draw(game.canvas)
        game.present(screen)
        assert screen.get_size() == size
    # Clicking the NASA link must map back through the same letterboxing.
    assert game.canvas_point((WIDTH, HEIGHT), (123, 45)) == (123, 45)
    assert game.canvas_point((1600, 1200), (800, 600)) == (400.0, 300.0)
    assert game.canvas_point((1000, 600), (500, 300)) == (400.0, 300.0)
    assert game.canvas_point((1000, 800), (500, 400)) == (400.0, 300.0)
    pygame.display.set_mode((WIDTH, HEIGHT))
