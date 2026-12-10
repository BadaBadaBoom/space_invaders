"""Game state, collisions, waves, scoring, and state transitions."""

from __future__ import annotations

import math
import random
import threading

import pygame

from assets import (
    load_avatar_tiles,
    load_font,
    make_pulp_background,
    make_tone,
    make_wail,
    make_wave_stinger,
)
from config import (
    ALIEN_BULLET_SPEED,
    ALIEN_H,
    ALIEN_W,
    BOSS_EVERY,
    BOSS_COLOR,
    BOSS_CYCLE,
    BOSS_ENTRY_TIME,
    BOSS_FIRE_MAX,
    BOSS_FIRE_MIN,
    BOSS_H,
    BOSS_HP_BASE,
    BOSS_HP_SCALE,
    BOSS_HP_STEP,
    BOSS_LABELS,
    BOSS_LIGHT,
    BOSS_MODULE_COLORS,
    BOSS_MODULE_HINTS,
    BOSS_MODULE_HP,
    BOSS_MODULE_LAYOUTS,
    BOSS_MODULE_POINTS,
    BOSS_RAGE_FIRE_SCALE,
    BOSS_RAGE_SWAY_SCALE,
    BOSS_SCORE_BASE,
    BOSS_SCORE_STEP,
    BOSS_SWAY,
    BOSS_SWAY_SPEED,
    BOSS_VOLLEY_SPEED,
    BOSS_W,
    BOSS_Y,
    BOMBER_COL,
    BOMBER_COLOR,
    BOMBER_DROP_MAX,
    BOMBER_DROP_MIN,
    BOMBER_FIRST_DROP,
    BOMBER_POINTS_BONUS,
    BOMBER_ROW,
    BOMBER_START_WAVE,
    COLS,
    CHAIN_MAX_MULTIPLIER,
    COMBO_WINDOW,
    COMMANDER_AURA_SCALE,
    COMMANDER_BULLET_SCALE,
    COMMANDER_COL,
    COMMANDER_COLOR,
    COMMANDER_POINTS_BONUS,
    COMMANDER_ROW,
    COMMANDER_START_WAVE,
    DASH_COOLDOWN,
    DASH_END_GRACE,
    DASH_SPEED,
    DASH_TAP_WINDOW,
    DASH_TIME,
    DIVE_ACCEL,
    DIVE_FIRST_DELAY,
    DIVE_INTERVAL,
    DIVE_MAX_GROUP,
    DIVE_MAX_VY,
    DIVE_MIN_ALIVE,
    DIVE_SPEED_X,
    DIVE_START_VY,
    DIVE_TURN,
    DREAD_RAIL_SPEED,
    DRIFTER_LIFE,
    DRIFTER_RESPAWN,
    DRIFTER_SPAWN_DELAY,
    DRIFTER_SPEED_MAX,
    DRIFTER_SPEED_MIN,
    DROP_DISTANCE,
    FIELD_TOP,
    FLOOR_Y,
    FORMATION_BASE_SPEED,
    FORMATION_SPEED_RAMP,
    FORMATION_THINNING_SPEED,
    FORMATION_TOP,
    GAMEOVER_ARTICLE_DELAY,
    GAP_X,
    GAP_Y,
    HEIGHT,
    HELP_PAGES,
    HIVE_DIVE_SCALE,
    HURT_FLASH_TIME,
    LANDING_Y,
    LEADERBOARD_ROWS,
    LEFT_WALL,
    MAX_PLAYER_BULLETS,
    MINE_COLOR,
    MINE_MAX,
    MINE_POINTS,
    MINE_SIZE,
    MUZZLE_FLASH_TIME,
    MUTATOR_CONVOY_UFO_DELAY,
    MUTATOR_CYCLE,
    MUTATOR_DETAILS,
    MUTATOR_FRENZY_DIVE_SCALE,
    MUTATOR_LABELS,
    MUTATOR_OVERCHARGE_FIRE_SCALE,
    MUTATOR_OVERCHARGE_SCORE_SCALE,
    MUTATOR_START_WAVE,
    PINCER_GAP,
    PLAYER_BULLET_SPEED,
    PLAYER_FIRE_COOLDOWN,
    PLAYER_H,
    PLAYER_SPEED,
    PLAYER_W,
    POPUP_LIFE,
    POWERUP_COLORS,
    POWERUP_DROP_CHANCE,
    POWERUP_KINDS,
    POWERUP_RAPID_SCALE,
    POWERUP_RAPID_TIME,
    POWERUP_SIZE,
    POWERUP_TRIPLE_TIME,
    POWERUP_WEIGHTS,
    RIGHT_WALL,
    ROW_COLORS,
    ROW_POINTS,
    ROWS,
    RECORD_BANNER_TIME,
    SHIP_PALETTES,
    SHAKE_BOSS_MODULE,
    SHAKE_BOSS_RAGE,
    SHAKE_DRIFTER,
    SHAKE_LIFE_LOST,
    SHAKE_RECORD,
    SHAKE_UFO,
    SHIELD_BLINK_INTERVAL,
    SHIELD_BLINK_TIME,
    SHIELD_W,
    SHIELD_Y,
    SHIELDER_ARMOR,
    SHIELDER_COLOR,
    SHIELDER_POINTS_BONUS,
    SHIELDS,
    SIEGE_FIRE_SCALE,
    TURRET_AIM_TIME,
    TURRET_BULLET_COLOR,
    TURRET_BULLET_SPEED,
    TURRET_COLS,
    TURRET_CORE_COLOR,
    TURRET_FIRE_MAX,
    TURRET_FIRE_MIN,
    TURRET_POINTS_BONUS,
    TURRET_ROW,
    TURRET_WAVE_SCALE,
    UFO_COLOR,
    UFO_FIRST_DELAY,
    UFO_H,
    UFO_LIGHT,
    UFO_POINTS,
    UFO_RESPAWN,
    UFO_SPEED_MAX,
    UFO_SPEED_MIN,
    UFO_W,
    UFO_Y,
    WAVE_INTRO_BOSS_TIME,
    WAVE_INTRO_TIME,
    WAVE_MEDAL_BONUSES,
    WAVE_MEDAL_SILVER_LOSS,
    WAVE_SCRIPT_CYCLE,
    WAVE_SCRIPT_DETAILS,
    WAVE_SCRIPT_SHORT,
    WIDTH,
    clamp,
)
from deps import metal
from entities import (
    Alien,
    Boss,
    BossModule,
    Bullet,
    Drifter,
    Mine,
    Player,
    PowerUp,
    Shield,
    Ufo,
)
from leaderboard import Leaderboard
from modes import MODE_LABELS, MODES, daily_seed, today_key
from render import RenderMixin
from settings import (CRT_PRESETS, DEFAULT_SETTINGS, SETTINGS_ITEMS,
                      SHAKE_STEPS)
from workers import lower_worker_priority


class CoverPrefetcher:
    """Generate pulp-paperback covers on a worker thread, always one ahead.

    Covers are expensive (~250 ms each), so doing them on the main thread
    caused a visible stutter at every wave transition.  This prefetches them
    asynchronously using a dedicated RNG so the next wave's backdrop is
    usually already waiting when the transition happens.
    """

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.lock = threading.Lock()
        self.ready: pygame.Surface | None = None
        self.thread: threading.Thread | None = None
        self._closing = False
        self._start_next()

    def _start_next(self) -> None:
        """Launch a worker to render the next cover."""
        if self._closing:
            return
        seed = self.rng.getrandbits(48)
        self.thread = threading.Thread(
            target=self._render, args=(seed,), daemon=True)
        self.thread.start()

    def _render(self, seed: int) -> None:
        """Render one cover and publish it under the lock."""
        lower_worker_priority()
        try:
            surf = make_pulp_background(random.Random(seed))
        except Exception:  # noqa: BLE001 - a bad cover falls back to a gradient
            surf = make_pulp_background(random.Random(seed ^ 0xBADBEEF))
        with self.lock:
            self.ready = surf

    def start_next(self) -> None:
        """Start the next cover only when no render is already in flight."""
        if self._closing:
            return
        if self.ready is not None:
            return
        if self.thread is not None and self.thread.is_alive():
            return
        self._start_next()

    def shutdown(self) -> None:
        """Stop prefetching and wait for the in-flight cover to finish.

        The renderer touches pygame state, so it must not be alive when the
        display is torn down (``pygame.quit()``).  Idempotent.
        """
        self._closing = True
        thread = self.thread
        if thread is not None and thread.is_alive():
            thread.join()

    def take(self, block: bool = False, timeout: float | None = None,
             start_next: bool = False) -> pygame.Surface | None:
        """Consume the ready cover, if any.

        Blocking waits for the current worker to finish; non-blocking simply
        returns whatever has landed since the last take.  The next render is
        started by ``start_next()`` during the wave-intro freeze.
        """
        if block and self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout)
        with self.lock:
            surf = self.ready
            self.ready = None
        if surf is not None and start_next:
            self.start_next()
        return surf


class Game(RenderMixin):
    def __init__(self, seed: int | None = None,
                 leaderboard: Leaderboard | None = None,
                 mode: str = "standard",
                 daily_key: str | None = None,
                 settings: dict | None = None,
                 profile: dict | None = None) -> None:
        self.rng = random.Random(seed)
        self.font_big = load_font(54, bold=True)
        self.font_mid = load_font(28)
        self.font_small = load_font(18)
        self.font_tiny = load_font(15)
        self.font_hud = load_font(15)
        self.sounds = {
            "shoot": make_tone(880, 70, 0.12),
            "hit": make_tone(220, 90, 0.16),
            "boom": make_tone(120, 260, 0.20),
            "wave": make_wave_stinger(0.22),
            "clank": make_tone(330, 45, 0.10),
            "blast": make_tone(82, 320, 0.22),
            "power": make_tone(1046, 120, 0.14),
            "dash": make_tone(520, 55, 0.10),
            "dive": make_tone(1150, 90, 0.12),
            "shield": make_tone(560, 55, 0.10),
            "turret": make_tone(300, 90, 0.14),
            "mine": make_tone(210, 75, 0.12),
            "wail": make_wail(1900, 620, 420, 0.24),
            "rage": make_wail(360, 110, 520, 0.26),
        }
        # Kill-chain chirps climb a little with every link in the chain.
        for tier in range(2, 9):
            self.sounds[f"combo{tier}"] = make_tone(
                440 + tier * 70, 42, 0.09)
        # Pre-render the beat-the-record boom once per Game instance, never
        # on the victory frame. Without numpy (metal is None), without the
        # synth hook, or without an initialised mixer we simply go without.
        if (metal is not None and hasattr(metal, "explosion")
                and pygame.mixer.get_init()):
            try:
                boom = pygame.mixer.Sound(buffer=metal.explosion())
                boom.set_volume(0.85)
            except Exception:  # noqa: BLE001 - synth failure: keep going
                boom = None
            if boom is not None:
                self.sounds["record"] = boom
        self.canvas = pygame.Surface((WIDTH, HEIGHT))
        # Rendering caches.  Labels, invader sprites, composed backdrops, and
        # full-screen overlays are deterministic, so painting them once and
        # reusing the surfaces is much cheaper than rebuilding every frame.
        self._text_cache: dict[tuple, pygame.Surface] = {}
        self._alien_sprites: dict[tuple, pygame.Surface] = {}
        self._shade_cache: dict[int, pygame.Surface] = {}
        self._powerup_sprites: dict[str, pygame.Surface] = {}
        self._powerup_glows: dict[tuple[int, int, int], pygame.Surface] = {}
        self._help_icons: dict[str, pygame.Surface] = {}
        self._bullet_glow_surface: pygame.Surface | None = None
        self._bg_gradient: pygame.Surface | None = None
        self._bg_composites: dict[int, tuple[pygame.Surface, pygame.Surface]] = {}
        self._gameover_layer: pygame.Surface | None = None
        self._gameover_sig: tuple | None = None
        self._gameover_panel: pygame.Rect | None = None
        self._gameover_link: pygame.Rect | None = None
        self._scaled: pygame.Surface | None = None
        self.avatar_tiles = load_avatar_tiles()
        self.leaderboard = leaderboard if leaderboard is not None else Leaderboard()
        self.mode = mode if mode in MODES else "standard"
        self.daily_key = (daily_key or today_key()
                          if self.mode == "daily" else None)
        self.daily_seed: int | None = None
        self.daily_available = True
        self.settings = dict(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(settings)
        self.profile = dict(profile or {})
        self.settings_dirty = False
        self.settings_index = 0
        self.settings_return_state = "title"
        self._apply_mode_board()
        self.score_return_state = "title"
        self.scores_board = self.mode
        self.scores_daily_key = self.daily_key
        self.score_scroll = 0
        # Two-step guard for erasing the board from the scores screen.
        self.clear_armed = False
        self.clear_hint_until = 0
        self.genre_bag: list[str] = []
        self.music_genre: str | None = None
        self.pulp_bg: pygame.Surface | None = None
        self._bg_prev: pygame.Surface | None = None
        self._bg_fade = 1.0
        self.cover_prefetcher: CoverPrefetcher | None = None
        self.stars = [
            (int(self.rng.uniform(0, WIDTH)), int(self.rng.uniform(0, HEIGHT)),
             self.rng.choice((1, 1, 1, 2)), self.rng.uniform(6, 26))
            for _ in range(90)
        ]
        self.invincible = False
        self.state = "title"  # title | playing | paused | gameover | scores | help
        self.help_return_state = "title"
        self.help_page = 0
        self.reset()

    def reset(self) -> None:
        self.player = Player(x=WIDTH / 2 - PLAYER_W / 2)
        self.player_bullets: list[Bullet] = []
        self.alien_bullets: list[Bullet] = []
        self.score = 0
        self.lives = 3
        self.wave = 1
        self.direction = 1
        self.fire_timer = 1.2
        self.alien_anim = 0.0
        # Per-run statistics for the high-score table.
        self.shots_fired = 0
        self.shots_hit = 0
        self.avatars_killed = 0
        self.bosses_killed = 0
        self.modules_destroyed = 0
        self.bunker_cells_shot = 0   # bunker cells wrecked by your bullets
        self.bunker_cells_total = 0  # cells deployed across all waves this run
        self.last_rank: int | None = None
        self.pending_record = False
        # Presentation-only feedback: screen shake and floating score numbers.
        self.shake_energy = 0.0
        self.shake_phase = 0.0
        self.popups: list[list] = []
        self.record_banner_time = 0.0
        self.record_banner_score = 0
        self.combo = 0
        self.combo_time = 0.0
        self.best_chain = 0
        self.wave_best_chain = 0
        self.wave_elapsed = 0.0
        self.gold_medals = 0
        self.silver_medals = 0
        self.bronze_medals = 0
        self.last_wave_medal = ""
        self.last_wave_bonus = 0
        self.last_wave_detail = ""
        # Short flow beats: a wave card between rounds, a red hit vignette,
        # and the fade-in of the game-over screen.
        self.wave_intro_time = 0.0
        self.wave_intro_total = 0.0
        self.wave_intro_title = ""
        self.wave_intro_subtitle = ""
        self.wave_intro_detail = ""
        self.wave_intro_boss = False
        self.wave_intro_bonus = 0
        self.hurt_flash = 0.0
        self.game_over_time = 0.0
        self.article_input_lock = 0.0
        # Music state mirrored from main for the pause screen.
        self.music_enabled = True
        self.music_muted = False
        self.music_volume_percent = 0
        # The mystery saucer, if one is crossing, and the countdown to the next.
        self.ufo: Ufo | None = None
        self.ufo_timer = self.rng.uniform(*UFO_FIRST_DELAY)
        # Capsules falling toward the ship.
        self.powerups: list[PowerUp] = []
        # Last tap per direction, for the double-tap dash.
        self.last_tap: dict[int, float] = {}
        # NASA story card for the game-over screen (set by main).
        self.story = None
        self.story_loading = False
        # Snapshot the board's best so this run can celebrate beating it once.
        self.record_to_beat = self.leaderboard.best
        self.record_beaten = False
        self.genre_bag = []
        self.music_genre = None
        self.next_music_genre = None
        # Covers are rendered on a worker thread.  A run start reuses the
        # prefetcher, so a cover prepared on the title screen or during the
        # previous game's intro is available immediately.
        if self.cover_prefetcher is None:
            self.cover_prefetcher = CoverPrefetcher(self.rng.getrandbits(64))
        self.cover_pending = False
        self.pulp_bg = None
        self._bg_prev = None
        self._bg_fade = 1.0
        self._bg_composites.clear()
        # A new run always gets a fresh game-over card.
        self._gameover_layer = None
        self._gameover_sig = None
        self._gameover_panel = None
        self._gameover_link = None
        self.spawn_wave()

    def spawn_wave(self) -> None:
        self.aliens: list[Alien] = []
        self.boss: Boss | None = None
        self.wave_script = self.wave_script_for(self.wave)
        self.wave_mutator = self.wave_mutator_for(self.wave)
        self.boss_phase = 0.0
        self.boss_flash = 0.0
        self.boss_volley = BOSS_FIRE_MAX
        self.boss_volley_index = 0
        self.boss_entry = 0.0
        self.boss_raged = False
        self.boss_ghost_hp = 0
        self.victory_timer = 0.0
        # Direct spawns (tests, resets) start hot; start()/next_wave() add the
        # intro card afterwards.
        self.wave_intro_time = 0.0
        self.wave_intro_bonus = 0
        self.combo = 0
        self.combo_time = 0.0
        if self.wave % BOSS_EVERY == 0 and self.mode != "classic":
            self.spawn_boss()
        else:
            self.spawn_formation()
        self.direction = 1
        self.player_bullets.clear()
        self.alien_bullets.clear()
        self.mines: list[Mine] = []
        self.debris: list[list[float]] = []
        self.rings: list[list[float]] = []
        self.flashes: list[list[float]] = []
        self.drifters: list[Drifter] = []
        self.drifter_timer = DRIFTER_SPAWN_DELAY
        self.dive_timer = self.rng.uniform(*DIVE_FIRST_DELAY)
        if self.wave_mutator == "convoy":
            self.ufo = None
            self.ufo_timer = MUTATOR_CONVOY_UFO_DELAY
        if self.wave_script == "turret":
            self.turret_timer = (
                self.rng.uniform(TURRET_FIRE_MIN, TURRET_FIRE_MAX)
                * TURRET_WAVE_SCALE)
        else:
            self.turret_timer = 0.0
        self.shields = self.make_shields()
        self.bunker_cells_total += sum(s.alive_cells() for s in self.shields)
        # Snapshot the run and wave so a clear can be scored fairly.
        self.wave_start_lives = self.lives
        self.wave_start_bunker_cells = sum(
            s.alive_cells() for s in self.shields)
        self.wave_start_shots = self.shots_fired
        self.wave_start_hits = self.shots_hit
        self.wave_best_chain = 0
        self.wave_elapsed = 0.0
        # Boss fights phase the bunkers out; ordinary waves keep them solid.
        self.shields_active = True
        self.shield_blink_left = 0.0
        self.shield_blink_wait = (self.rng.uniform(*SHIELD_BLINK_INTERVAL)
                                  if self.boss is not None else 0.0)
        self.fire_timer = max(0.45, 1.3 - 0.1 * (self.wave - 1))
        self.alien_anim = 0.0

        # New wave, new cover painting and a fresh genre of music. Keep one
        # genre composed ahead so the next track can be prepared in advance.
        self.music_genre = self.next_music_genre or self.choose_music_genre()
        self.next_music_genre = self.choose_music_genre()
        # Swap in the prefetched cover for this wave.  The first wave blocks
        # until a cover is ready; later waves take it if it has landed or mark
        # it pending so update_feedback adopts it lazily without ever pulling
        # in the *next* wave's cover early.
        if self.cover_prefetcher is not None:
            new_bg = self.cover_prefetcher.take(block=False, timeout=2.0)
            if new_bg is not None:
                self.adopt_cover(new_bg)
                self.cover_pending = False
            else:
                self.cover_pending = True

    def wave_script_for(self, wave: int) -> str:
        """Wave 1 stays classic; later non-boss waves rotate the scripts."""
        if self.mode == "classic" or wave <= 1 or wave % BOSS_EVERY == 0:
            return ""
        # Boss waves do not consume a slot, so the cycle resumes cleanly
        # after every capital ship.
        prior_bosses = (wave - 1) // BOSS_EVERY
        index = wave - 2 - prior_bosses
        return WAVE_SCRIPT_CYCLE[index % len(WAVE_SCRIPT_CYCLE)]

    def wave_mutator_for(self, wave: int) -> str:
        """One mutator per later non-boss wave, in a boss-safe rotation."""
        if (self.mode == "classic" or wave < MUTATOR_START_WAVE
                or wave % BOSS_EVERY == 0):
            return ""
        prior_bosses = (MUTATOR_START_WAVE - 1) // BOSS_EVERY
        count = (wave - MUTATOR_START_WAVE + 1
                 - (wave // BOSS_EVERY - prior_bosses))
        return MUTATOR_CYCLE[(count - 1) % len(MUTATOR_CYCLE)]

    def spawn_formation(self) -> None:
        """Build the fleet, applying the wave script's shape and archetypes."""
        script = self.wave_script
        extra = max(0, PINCER_GAP - GAP_X) if script == "pincer" else 0
        span = COLS * ALIEN_W + (COLS - 1) * GAP_X + extra
        left = (WIDTH - span) // 2
        inner = (COLS // 2 - 1, COLS // 2)
        for row in range(ROWS):
            for col in range(COLS):
                role, armor = "grunt", 0
                if self.mode != "classic":
                    if (script == "pincer" and row == ROWS - 1
                            and col in inner):
                        role, armor = "shielder", SHIELDER_ARMOR
                    elif (script == "turret" and row == TURRET_ROW
                          and col in TURRET_COLS):
                        role = "turret"
                    elif (self.wave >= COMMANDER_START_WAVE
                          and row == COMMANDER_ROW
                          and col == COMMANDER_COL):
                        role = "commander"
                    elif (self.wave >= BOMBER_START_WAVE
                          and row == BOMBER_ROW and col == BOMBER_COL):
                        role = "bomber"
                drop_timer = (self.rng.uniform(*BOMBER_FIRST_DROP)
                              if role == "bomber" else 0.0)
                x = (left + col * (ALIEN_W + GAP_X)
                     + (extra if col >= COLS // 2 else 0))
                self.aliens.append(Alien(
                    col=col,
                    row=row,
                    x=x,
                    y=FORMATION_TOP + row * (ALIEN_H + GAP_Y),
                    role=role,
                    armor=armor,
                    drop_timer=drop_timer,
                ))

    def boss_kind_for(self, wave: int) -> str:
        """Rotate the three capital ships, one per boss tier."""
        tier = max(1, wave // BOSS_EVERY)
        return BOSS_CYCLE[(tier - 1) % len(BOSS_CYCLE)]

    def make_boss_modules(self, kind: str, tier: int) -> list[BossModule]:
        """Build a boss's optional weak points, scaled with the tier."""
        modules = []
        for module_kind, ox, oy, w, h in BOSS_MODULE_LAYOUTS[kind]:
            hp = BOSS_MODULE_HP[module_kind] + max(0, tier - 1)
            modules.append(BossModule(
                kind=module_kind,
                ox=ox,
                oy=oy,
                w=w,
                h=h,
                hp=hp,
                max_hp=hp,
                points=(BOSS_MODULE_POINTS[module_kind]
                        + 25 * max(0, tier - 1)),
            ))
        return modules

    def spawn_boss(self) -> None:
        """Field the wave's boss: tougher and richer with every fifth wave."""
        tier = self.wave // BOSS_EVERY           # 1 on wave 5, 2 on wave 10
        kind = self.boss_kind_for(self.wave)
        hp = int((BOSS_HP_BASE + BOSS_HP_STEP * (tier - 1))
                 * BOSS_HP_SCALE[kind])
        self.boss = Boss(
            x=(WIDTH - BOSS_W) / 2,
            y=-BOSS_H,
            hp=hp,
            max_hp=hp,
            points=BOSS_SCORE_BASE + BOSS_SCORE_STEP * (tier - 1),
            kind=kind,
            modules=self.make_boss_modules(kind, tier),
        )
        self.boss_entry = BOSS_ENTRY_TIME
        self.boss_raged = False
        self.boss_ghost_hp = hp
        self.boss_gate_index = 0
        self.fire_timer = BOSS_FIRE_MAX

    def choose_music_genre(self) -> str | None:
        """Cycle through the genre bag so no two waves share a style."""
        if metal is None:
            return None
        if not self.genre_bag:
            self.genre_bag = list(metal.GENRES)
            self.rng.shuffle(self.genre_bag)
            if (len(self.genre_bag) > 1
                    and self.genre_bag[-1] == self.music_genre):
                self.genre_bag[0], self.genre_bag[-1] = (
                    self.genre_bag[-1], self.genre_bag[0])
        return self.genre_bag.pop()

    def make_shields(self) -> list[Shield]:
        span = RIGHT_WALL - LEFT_WALL
        gap = (span - SHIELDS * SHIELD_W) / (SHIELDS + 1)
        return [
            Shield(int(LEFT_WALL + gap + i * (SHIELD_W + gap)), SHIELD_Y,
                   seed=i + self.wave, classic=self.mode == "classic")
            for i in range(SHIELDS)
        ]

    def _apply_mode_board(self) -> None:
        """Point the score table at the board for the selected mode."""
        if self.mode == "daily":
            self.daily_key = self.daily_key or today_key()
            self.daily_seed = daily_seed(self.daily_key)
            self.leaderboard.set_board("daily", self.daily_key)
        else:
            self.daily_key = None
            self.daily_seed = None
            self.leaderboard.set_board(self.mode)

    def set_mode(self, mode: str, daily_key: str | None = None) -> None:
        """Select Standard, Daily or Classic from the title/game-over menu."""
        if mode not in MODES:
            return
        self.mode = mode
        self.daily_key = (daily_key or today_key()
                          if mode == "daily" else None)
        self._apply_mode_board()
        self.scores_board = self.mode
        self.scores_daily_key = self.daily_key
        self.record_to_beat = self.leaderboard.best
        self.record_beaten = False

    def start(self) -> None:
        if self.mode == "daily":
            # Re-key at launch in case the clock crossed midnight while the
            # title screen was open, then rewind the run RNG to the daily seed.
            self.daily_key = today_key()
            self.daily_seed = daily_seed(self.daily_key)
            self.rng.seed(self.daily_seed)
            if self.cover_prefetcher is not None:
                self.cover_prefetcher.shutdown()
            self.cover_prefetcher = None
        self._apply_mode_board()
        self.reset()
        self.state = "playing"
        self.begin_wave_intro(cleared=False)

    def shutdown(self) -> None:
        """Stop background pygame work before the display is torn down."""
        if self.cover_prefetcher is not None:
            self.cover_prefetcher.shutdown()

    def wave_intro_hints(self) -> list[str]:
        """First-appearance hints for the later archetypes."""
        if self.mode == "classic":
            return []
        hints = []
        if self.wave == COMMANDER_START_WAVE:
            hints.append("COMMANDER BUFFS FIRE")
        if self.wave == BOMBER_START_WAVE:
            hints.append("BOMBERS DROP MINES")
        return hints

    def begin_wave_intro(self, cleared: bool = False) -> None:
        """Put a short card in front of the new wave and freeze the fight."""
        boss = self.wave % BOSS_EVERY == 0 and self.mode != "classic"
        self.wave_intro_total = (WAVE_INTRO_BOSS_TIME if boss
                                 else WAVE_INTRO_TIME)
        self.wave_intro_time = self.wave_intro_total
        short = WAVE_SCRIPT_SHORT.get(getattr(self, "wave_script", ""), "")
        mutator = getattr(self, "wave_mutator", "")
        self.wave_intro_title = (f"WAVE {self.wave} · {short}" if short
                                 else f"WAVE {self.wave}")
        self.wave_intro_boss = boss
        self.wave_intro_detail = ""
        if boss:
            kind = self.boss_kind_for(self.wave)
            self.wave_intro_subtitle = (
                f"{BOSS_LABELS[kind]} · CAPITAL SHIP INBOUND")
            self.wave_intro_detail = BOSS_MODULE_HINTS[kind]
        elif cleared:
            medal = self.last_wave_medal
            if medal:
                self.wave_intro_subtitle = (
                    f"WAVE CLEAR · {medal.upper()} MEDAL "
                    f"+{100 + self.last_wave_bonus}")
            else:
                self.wave_intro_subtitle = "WAVE CLEAR · +100"
            extras = self.wave_intro_hints()
            if mutator:
                extras.insert(
                    0, f"{MUTATOR_LABELS[mutator]} · {MUTATOR_DETAILS[mutator]}")
            self.wave_intro_detail = self.last_wave_detail
            if extras:
                self.wave_intro_detail += "    " + " · ".join(extras)
        else:
            if mutator:
                self.wave_intro_subtitle = (
                    f"{MUTATOR_LABELS[mutator]} · DEFEND THE LINE")
            else:
                self.wave_intro_subtitle = "DEFEND THE LINE"
            parts = [WAVE_SCRIPT_DETAILS.get(
                getattr(self, "wave_script", ""), "")]
            if mutator:
                parts.append(MUTATOR_DETAILS[mutator])
            parts.extend(self.wave_intro_hints())
            self.wave_intro_detail = " · ".join(p for p in parts if p)
        self.wave_intro_bonus = (100 + self.last_wave_bonus
                                 if cleared else 0)
        # Use the frozen intro to paint the cover for the following wave.
        if self.cover_prefetcher is not None:
            self.cover_prefetcher.start_next()

    def alive_aliens(self) -> list[Alien]:
        return [a for a in self.aliens if a.alive]

    def formation_aliens(self) -> list[Alien]:
        return [a for a in self.aliens if a.alive and not a.diving]

    def wave_speed_scale(self) -> float:
        return 1.0 + FORMATION_SPEED_RAMP * (self.wave - 1)

    def formation_speed(self) -> float:
        alive = sum(1 for a in self.aliens if a.alive)
        frac = alive / (COLS * ROWS)
        return ((FORMATION_BASE_SPEED
                 + FORMATION_THINNING_SPEED * (1.0 - frac))
                * self.wave_speed_scale())

    def commander_alive(self) -> bool:
        """The commander's aura lasts until the alien itself is destroyed."""
        return any(a.alive and a.role == "commander" for a in self.aliens)

    def boss_descent_speed(self) -> float:
        """Vertical px/s matching the full formation's average drop pace."""
        fleet_width = COLS * ALIEN_W + (COLS - 1) * GAP_X
        travel = max(1.0, (RIGHT_WALL - LEFT_WALL) - fleet_width)
        return (FORMATION_BASE_SPEED * self.wave_speed_scale()
                / travel * DROP_DISTANCE)

    def update(self, dt: float, move: int = 0, fire: bool = False) -> None:
        """Advance one frame. `move` is -1/0/1, `fire` is edge-triggered."""
        if self.state != "playing":
            return
        if self.record_banner_time > 0:
            # Hold the fight while the record marquee rolls, so the
            # celebration can never get the player killed.
            return
        if self.wave_intro_time > 0:
            # The wave card is the player's breather between fights.
            return
        dt = min(dt, 1 / 30)  # keep physics sane after a window stall
        self.wave_elapsed += dt

        self.update_player(dt, move, fire)
        self.update_bullets(dt)
        self.update_aliens(dt)
        self.update_divers(dt)
        self.update_boss(dt)
        self.update_shields(dt)
        self.update_alien_fire(dt)
        self.update_turrets(dt)
        self.update_bombers(dt)
        self.update_mines(dt)
        self.update_drifters(dt)
        self.update_ufo(dt)
        self.update_powerups(dt)
        self.check_collisions()

        if self.victory_timer > 0:
            # Let the boss explosion play before the next wave rolls in.
            self.victory_timer = max(0.0, self.victory_timer - dt)
        elif not self.alive_aliens() and self.boss is None:
            self.next_wave()
        elif (self.boss is not None
              and self.boss.y + BOSS_H >= LANDING_Y):
            self.game_over()
        elif self.lowest_alien_y() + ALIEN_H >= LANDING_Y:
            self.game_over()

        # Record only after every collision this frame has been resolved, so
        # the badge that lands the killing blow still counts toward the run.
        if self.state == "gameover":
            self.record_score()

    def update_player(self, dt: float, move: int, fire: bool) -> None:
        p = self.player
        p.invulnerable = max(0.0, p.invulnerable - dt)
        p.cooldown = max(0.0, p.cooldown - dt)
        p.rapid = max(0.0, p.rapid - dt)
        p.triple = max(0.0, p.triple - dt)
        p.dash_grace = max(0.0, p.dash_grace - dt)
        p.dash_cooldown = max(0.0, p.dash_cooldown - dt)
        p.muzzle = max(0.0, p.muzzle - dt)

        if p.dash_time > 0:
            # The burst overrides held movement for its short duration.
            p.dash_time = max(0.0, p.dash_time - dt)
            p.x = clamp(p.x + p.dash_dir * DASH_SPEED * dt, LEFT_WALL,
                        RIGHT_WALL - PLAYER_W)
            p.move_dir = p.dash_dir
        elif move:
            p.x = clamp(p.x + move * PLAYER_SPEED * dt, LEFT_WALL,
                        RIGHT_WALL - PLAYER_W)
            p.move_dir = move
        else:
            p.move_dir = 0

        limit = MAX_PLAYER_BULLETS * (3 if p.triple > 0 else 1)
        if fire and p.cooldown <= 0 and len(self.player_bullets) < limit:
            p.cooldown = PLAYER_FIRE_COOLDOWN * (
                POWERUP_RAPID_SCALE if p.rapid > 0 else 1.0)
            spread = (-10, 0, 10) if p.triple > 0 else (0,)
            for offset in spread:
                self.player_bullets.append(Bullet(
                    x=p.center_x + offset - 2, y=p.y - 14,
                    vy=-PLAYER_BULLET_SPEED, from_player=True,
                ))
            self.shots_fired += len(spread)
            p.muzzle = MUZZLE_FLASH_TIME
            self.play("shoot")

    def dash(self, direction: int) -> bool:
        """Start a burst; False while cooling down or outside active play."""
        player = self.player
        if (self.state != "playing" or direction == 0
                or player.dash_cooldown > 0 or player.dash_time > 0):
            return False
        player.dash_time = DASH_TIME
        player.dash_grace = DASH_TIME + DASH_END_GRACE
        player.dash_cooldown = DASH_COOLDOWN
        player.dash_dir = direction
        self.spawn_sparks(player.x + PLAYER_W / 2, player.y + PLAYER_H / 2)
        self.play("dash")
        return True

    def tap(self, direction: int, now: float | None = None) -> bool:
        """Note a fresh tap; the second one inside the window starts a dash."""
        if self.mode == "classic":
            return False
        stamp = (pygame.time.get_ticks() / 1000.0 if now is None else now)
        previous = self.last_tap.get(direction, -1e9)
        self.last_tap[direction] = stamp
        if stamp - previous <= DASH_TAP_WINDOW:
            return self.dash(direction)
        return False

    def update_bullets(self, dt: float) -> None:
        for b in self.player_bullets + self.alien_bullets:
            b.update(dt)
        self.player_bullets = [
            b for b in self.player_bullets
            if FIELD_TOP <= b.y < HEIGHT and -40 <= b.x <= WIDTH + 40
        ]
        self.alien_bullets = [
            b for b in self.alien_bullets
            if b.y + b.height <= FLOOR_Y and -40 <= b.x <= WIDTH + 40
        ]

    def update_aliens(self, dt: float) -> None:
        alive = self.formation_aliens()
        if not alive:
            return
        step = self.direction * self.formation_speed() * dt
        min_x = min(a.x for a in alive)
        max_x = max(a.x + ALIEN_W for a in alive)

        if (step > 0 and max_x + step > RIGHT_WALL) or (step < 0 and min_x + step < LEFT_WALL):
            for a in alive:
                a.y += DROP_DISTANCE
            self.direction *= -1
        else:
            for a in alive:
                a.x += step

        # Marching animation: faster as the formation thins out.
        self.alien_anim += dt * (2.0 + 6.0 * (1.0 - len(alive) / (COLS * ROWS)))

    def dive_interval_scale(self) -> float:
        """FRENZY shortens the wait between kamikaze groups."""
        return (MUTATOR_FRENZY_DIVE_SCALE
                if self.wave_mutator == "frenzy" else 1.0)

    def update_divers(self, dt: float) -> None:
        """Fly any dive-bombers, or count down to the next group."""
        if self.mode == "classic":
            return
        divers = [a for a in self.aliens if a.alive and a.diving]
        if not divers:
            # Wait for the boss entrance to finish before summoning minions.
            if self.boss is not None and self.boss_entry > 0:
                return
            self.dive_timer -= dt
            if self.dive_timer <= 0:
                if self.boss is not None:
                    self.start_boss_dive()
                    interval = self.rng.uniform(*DIVE_INTERVAL)
                    if self.boss.kind == "hive":
                        interval *= HIVE_DIVE_SCALE
                    self.dive_timer = interval * self.dive_interval_scale()
                elif len(self.formation_aliens()) > DIVE_MIN_ALIVE:
                    self.start_dive()
                    spread = max(0.55, 1.0 - 0.04 * (self.wave - 1))
                    self.dive_timer = (self.rng.uniform(*DIVE_INTERVAL)
                                       * spread * self.dive_interval_scale())
            return

        player = self.player
        for alien in divers:
            desired = clamp((player.center_x - (alien.x + ALIEN_W / 2)) * 2.2,
                            -DIVE_SPEED_X, DIVE_SPEED_X)
            alien.vx += (desired - alien.vx) * min(1.0, dt * DIVE_TURN)
            alien.vy = min(DIVE_MAX_VY, alien.vy + DIVE_ACCEL * dt)
            alien.x = clamp(alien.x + alien.vx * dt, LEFT_WALL,
                            RIGHT_WALL - ALIEN_W)
            alien.y += alien.vy * dt
            self.spawn_dive_ember(alien)
            if alien.y > FLOOR_Y:
                # It missed and left the arena.
                alien.alive = False
                self.spawn_sparks(alien.x + ALIEN_W / 2, FLOOR_Y - 4)
                continue
            if alien.rect().colliderect(player.rect()):
                alien.alive = False
                self.spawn_debris(alien)
                if (player.invulnerable <= 0 and player.dash_time <= 0
                        and player.dash_grace <= 0):
                    self.player_hit()

    def spawn_dive_ember(self, alien: Alien) -> None:
        """A couple of sparks peeling off the dive-bomber's burning trail."""
        if self.rng.random() > 0.85:
            return
        for _ in range(2):
            self.debris.append([
                alien.x + ALIEN_W / 2 + self.rng.uniform(-4, 4),
                alien.y + ALIEN_H / 2 + self.rng.uniform(-4, 4),
                -alien.vx * 0.25 + self.rng.uniform(-30.0, 30.0),
                -alien.vy * 0.25 + self.rng.uniform(-30.0, 30.0),
                0.30, 0.30,
                self.rng.choice(((255, 210, 120), (255, 140, 60),
                                 (255, 90, 40))),
                self.rng.choice((2, 3)),
            ])

    def dive_group_size(self) -> int:
        """How many kamikazes launch together this wave, chosen uniformly.

        Wave 1 sends one; wave 2 has an equal chance of one or two, wave 3
        adds a third option, and so on up to DIVE_MAX_GROUP from wave 5 on.
        """
        upper = min(DIVE_MAX_GROUP, max(1, self.wave))
        return self.rng.randint(1, upper)

    def start_dive(self) -> None:
        """Peel a group of formation aliens out into a simultaneous dive."""
        if self.mode == "classic":
            return
        candidates = self.formation_aliens()
        if not candidates:
            return
        group = min(self.dive_group_size(), len(candidates))
        for alien in self.rng.sample(candidates, group):
            alien.diving = True
            alien.charge = 0.0
            alien.vx = self.rng.choice((-1, 1)) * self.rng.uniform(40.0, 110.0)
            alien.vy = DIVE_START_VY
        self.play("dive")

    def start_boss_dive(self) -> None:
        """Summon kamikazes; the Hive spends its sacs to do so."""
        boss = self.boss
        if boss is not None and boss.kind == "hive":
            sacs = [m for m in boss.modules if m.kind == "sac" and m.alive]
            if not sacs:
                return
            count = self.rng.randint(1, min(DIVE_MAX_GROUP, 1 + len(sacs)))
            for _ in range(count):
                sac = self.rng.choice(sacs)
                rect = sac.rect_at(boss)
                x = clamp(rect.centerx - ALIEN_W / 2
                          + self.rng.uniform(-8.0, 8.0),
                          LEFT_WALL + 8, RIGHT_WALL - ALIEN_W - 8)
                y = boss.y + BOSS_H + self.rng.uniform(6.0, 24.0)
                self.aliens.append(Alien(
                    col=self.rng.randrange(COLS),
                    row=self.rng.randrange(ROWS),
                    x=x,
                    y=y,
                    diving=True,
                    vx=(self.rng.choice((-1, 1))
                        * self.rng.uniform(40.0, 110.0)),
                    vy=DIVE_START_VY,
                ))
                self.rings.append([
                    rect.centerx, rect.centery, 6.0, 0.34,
                    BOSS_MODULE_COLORS["sac"],
                ])
                self.flashes.append([
                    rect.centerx, rect.centery, 0.12, 0.12,
                    (255, 255, 255), 18.0,
                ])
            self.play("dive")
            return
        count = self.rng.randint(1, DIVE_MAX_GROUP)
        for _ in range(count):
            row = self.rng.randrange(ROWS)
            x = self.rng.uniform(LEFT_WALL + 8, RIGHT_WALL - ALIEN_W - 8)
            # Keep the portals below the hull so a summoned diver is visible
            # from the moment it appears instead of hiding behind the boss.
            y = self.rng.uniform(BOSS_Y + BOSS_H + 10, SHIELD_Y - 90)
            alien = Alien(
                col=self.rng.randrange(COLS),
                row=row,
                x=x,
                y=y,
                diving=True,
                vx=self.rng.choice((-1, 1)) * self.rng.uniform(40.0, 110.0),
                vy=DIVE_START_VY,
            )
            self.aliens.append(alien)
            cx, cy = x + ALIEN_W / 2, y + ALIEN_H / 2
            colour = ROW_COLORS[row % len(ROW_COLORS)]
            # A brief arrival ring and flash telegraph the portal.
            self.rings.append([cx, cy, 6.0, 0.34, colour])
            self.flashes.append([cx, cy, 0.12, 0.12, (255, 255, 255), 18.0])
        self.play("dive")

    def update_boss(self, dt: float) -> None:
        """Hover, sway and volley. The boss never joins a formation march."""
        boss = self.boss
        if boss is None:
            return
        if self.boss_ghost_hp > boss.hp:
            self.boss_ghost_hp = max(
                boss.hp, self.boss_ghost_hp - boss.max_hp * 0.8 * dt)
        self.boss_phase += dt
        sway_speed = BOSS_SWAY_SPEED * (
            BOSS_RAGE_SWAY_SCALE if self.boss_raged else 1.0)
        sway = math.sin(self.boss_phase * sway_speed) * BOSS_SWAY
        boss.x = clamp((WIDTH - BOSS_W) / 2 + sway,
                       LEFT_WALL + 6, RIGHT_WALL - BOSS_W - 6)
        self.boss_flash = max(0.0, self.boss_flash - dt)
        for module in boss.modules:
            module.flash = max(0.0, module.flash - dt)
        if self.boss_entry > 0:
            # Slide down from above the arena before the fight begins.
            self.boss_entry = max(0.0, self.boss_entry - dt)
            progress = 1.0 - self.boss_entry / BOSS_ENTRY_TIME
            ease = 1.0 - (1.0 - progress) ** 3
            boss.y = -BOSS_H + (BOSS_Y + BOSS_H) * ease
            if self.boss_entry == 0:
                boss.y = BOSS_Y
            return
        # Descend at the same average pace as a full formation, stopping at
        # the landing line (reaching it ends the run, just like the fleet).
        boss.y = min(LANDING_Y - BOSS_H,
                     boss.y + self.boss_descent_speed() * dt)
        self.boss_volley -= dt
        if self.boss_volley <= 0:
            self.fire_boss_volley()
            interval = self.rng.uniform(BOSS_FIRE_MIN, BOSS_FIRE_MAX)
            if self.boss_raged:
                interval *= BOSS_RAGE_FIRE_SCALE
            self.boss_volley = interval

    def update_shields(self, dt: float) -> None:
        """Phase boss-fight bunkers out and back without repairing them."""
        if self.boss is None:
            self.shields_active = True
            self.shield_blink_left = 0.0
            return
        if self.boss_entry > 0:
            # Let the boss arrive behind full cover.
            return
        if self.shields_active:
            self.shield_blink_wait -= dt
            if self.shield_blink_wait <= 0:
                self.shields_active = False
                self.shield_blink_left = SHIELD_BLINK_TIME
        else:
            self.shield_blink_left -= dt
            if self.shield_blink_left <= 0:
                self.shields_active = True
                self.shield_blink_wait = self.rng.uniform(
                    *SHIELD_BLINK_INTERVAL)

    def spawn_boss_bullet(self, cx: float, y: float, vy: float,
                          vx: float = 0.0, kind: str = "boss") -> None:
        """Fire one boss bolt centred on *cx*, with the right hull width."""
        width = 8 if kind == "heavy" else 6
        self.alien_bullets.append(Bullet(
            x=cx - width / 2,
            y=y,
            vx=vx,
            vy=vy,
            from_player=False,
            kind=kind,
        ))

    def fire_boss_volley(self) -> None:
        """Dispatch the current capital ship's signature attack."""
        boss = self.boss
        if boss is None:
            return
        pattern = self.boss_volley_index % 3
        self.boss_volley_index += 1
        if boss.kind == "hive":
            self.fire_hive_volley(boss, pattern)
        elif boss.kind == "dreadnought":
            self.fire_dreadnought_volley(boss, pattern)
        else:
            self.fire_sentinel_volley(boss, pattern)

    def fire_sentinel_volley(self, boss: Boss, pattern: int) -> None:
        """Fan, aimed spread and rain, all weakened when gun pods die."""
        pods = sum(1 for m in boss.modules
                   if m.kind == "gun" and m.alive)
        cx = boss.x + BOSS_W / 2
        bottom = boss.y + BOSS_H
        if pattern == 0:
            count = 3 + pods
            for i in range(count):
                px = boss.x + 16 + i * (BOSS_W - 32) / max(1, count - 1)
                self.spawn_boss_bullet(px, bottom, ALIEN_BULLET_SPEED)
        elif pattern == 1:
            dx = self.player.center_x - cx
            dy = max(40.0, self.player.y - bottom)
            length = math.hypot(dx, dy)
            speed = BOSS_VOLLEY_SPEED
            vx = clamp(speed * dx / length, -180.0, 180.0)
            vy = max(80.0, speed * dy / length)
            if pods >= 2:
                offsets = (-14, 0, 14)
            elif pods == 1:
                offsets = (-10, 10)
            else:
                offsets = (0,)
            for offset in offsets:
                self.spawn_boss_bullet(cx + offset, bottom, vy, vx=vx)
        else:
            for _ in range(2 + 2 * pods):
                self.spawn_boss_bullet(
                    self.rng.uniform(LEFT_WALL, RIGHT_WALL),
                    bottom,
                    self.rng.uniform(ALIEN_BULLET_SPEED * 0.8,
                                     ALIEN_BULLET_SPEED * 1.35),
                )

    def fire_hive_volley(self, boss: Boss, pattern: int) -> None:
        """Brood bursts, slow spore rain and an aimed pair."""
        sacs = [m for m in boss.modules
                if m.kind == "sac" and m.alive]
        cx = boss.x + BOSS_W / 2
        bottom = boss.y + BOSS_H
        if pattern == 0:
            origins = [m.rect_at(boss).centerx for m in sacs] or [cx]
            for px in origins:
                vx = clamp((px - cx) * 1.2, -90.0, 90.0)
                self.spawn_boss_bullet(
                    px, bottom, ALIEN_BULLET_SPEED * 0.9,
                    vx=vx, kind="hive")
        elif pattern == 1:
            for _ in range(3 + len(sacs)):
                self.spawn_boss_bullet(
                    self.rng.uniform(LEFT_WALL, RIGHT_WALL),
                    bottom,
                    self.rng.uniform(ALIEN_BULLET_SPEED * 0.6,
                                     ALIEN_BULLET_SPEED * 0.9),
                    kind="hive",
                )
        else:
            dx = self.player.center_x - cx
            dy = max(40.0, self.player.y - bottom)
            length = math.hypot(dx, dy)
            speed = 280.0
            vx = clamp(speed * dx / length, -170.0, 170.0)
            vy = max(80.0, speed * dy / length)
            for offset in (-12, 12):
                self.spawn_boss_bullet(
                    cx + offset, bottom, vy, vx=vx, kind="hive")

    def fire_dreadnought_volley(self, boss: Boss, pattern: int) -> None:
        """Broadside, rail-cannon heavies, and a bullet wall with one gap."""
        cannons = [m for m in boss.modules
                   if m.kind == "cannon" and m.alive]
        cx = boss.x + BOSS_W / 2
        bottom = boss.y + BOSS_H
        if pattern == 0:
            for i in range(6):
                side = -1 if i % 2 == 0 else 1
                px = cx + side * (26 + (i // 2) * 14)
                vy = ALIEN_BULLET_SPEED * (1.0 if i % 2 == 0 else 0.85)
                self.spawn_boss_bullet(px, bottom, vy)
        elif pattern == 1:
            origins = ([m.rect_at(boss).centerx for m in cannons]
                       or [cx])
            for px in origins:
                dx = self.player.center_x - px
                dy = max(40.0, self.player.y - bottom)
                length = math.hypot(dx, dy)
                vx = clamp(DREAD_RAIL_SPEED * dx / length, -160.0, 160.0)
                vy = max(100.0, DREAD_RAIL_SPEED * dy / length)
                self.spawn_boss_bullet(
                    px, bottom, vy, vx=vx, kind="heavy")
        else:
            gap = 1 + (self.boss_gate_index % 7)
            self.boss_gate_index += 1
            for i in range(9):
                if i == gap:
                    continue
                px = LEFT_WALL + 20 + i * (
                    (RIGHT_WALL - LEFT_WALL - 40) / 8)
                self.spawn_boss_bullet(
                    px, bottom, ALIEN_BULLET_SPEED * 0.8)

    def boss_module_at(self, rect: pygame.Rect) -> BossModule | None:
        """The first live module under a player shot, if any."""
        boss = self.boss
        if boss is None:
            return None
        for module in boss.modules:
            if module.alive and rect.colliderect(module.rect_at(boss)):
                return module
        return None

    def damage_boss_module(self, module: BossModule) -> None:
        """Chip a weak point; destroying it removes part of the boss's kit."""
        boss = self.boss
        if boss is None or not module.alive:
            return
        module.hp -= 1
        module.flash = 0.09
        self.shots_hit += 1
        self.play("hit")
        rect = module.rect_at(boss)
        self.spawn_sparks(rect.centerx, rect.centery)
        if module.hp > 0:
            return
        module.alive = False
        self.modules_destroyed += 1
        colour = BOSS_MODULE_COLORS[module.kind]
        self.score += module.points
        self.spawn_popup(rect.centerx, rect.y - 4,
                         f"+{module.points}", colour)
        self.explode(rect.centerx, rect.centery,
                     [colour, (255, 255, 255), BOSS_LIGHT])
        self.add_shake(SHAKE_BOSS_MODULE)

    def damage_boss(self) -> None:
        boss = self.boss
        if boss is None:
            return
        boss.hp -= 1
        self.shots_hit += 1
        self.boss_flash = 0.09
        self.play("hit")
        self.spawn_sparks(
            boss.x + BOSS_W / 2
            + self.rng.uniform(-BOSS_W * 0.35, BOSS_W * 0.35),
            boss.y + BOSS_H * 0.7)
        if (not self.boss_raged
                and boss.hp * 2 <= boss.max_hp):
            self.trigger_boss_rage()
        if boss.hp <= 0:
            self.kill_boss()

    def trigger_boss_rage(self) -> None:
        """Crossing half health opens the boss's overdrive phase."""
        boss = self.boss
        if boss is None or self.boss_raged:
            return
        self.boss_raged = True
        self.add_shake(SHAKE_BOSS_RAGE)
        self.play("rage")
        cx, cy = boss.x + BOSS_W / 2, boss.y + BOSS_H / 2
        self.rings.append([cx, cy, 18.0, 0.5, (255, 110, 140)])
        self.flashes.append([cx, cy, 0.28, 0.28, (255, 190, 210), 42.0])
        for offset in (-BOSS_W * 0.32, 0.0, BOSS_W * 0.32):
            self.spawn_sparks(cx + offset, boss.y + BOSS_H * 0.6)
        self.spawn_popup(cx, boss.y - 20, "OVERDRIVE", (255, 120, 150))
        self.boss_volley = 0.25

    def kill_boss(self) -> None:
        boss = self.boss
        if boss is None:
            return
        self.boss = None
        self.boss_flash = 0.0
        self.bosses_killed += 1
        self.alien_bullets.clear()
        # The boss's summoned kamikazes die with it, and the bunkers return
        # for the victory beat whether they were phased out or not.
        for alien in self.aliens:
            if alien.alive:
                alien.alive = False
                self.spawn_sparks(alien.x + ALIEN_W / 2,
                                  alien.y + ALIEN_H / 2)
        self.shields_active = True
        self.shield_blink_left = 0.0
        self.score += boss.points
        cx, cy = boss.x + BOSS_W / 2, boss.y + BOSS_H / 2
        self.spawn_popup(cx, boss.y, f"+{boss.points}", BOSS_LIGHT)
        palette = [BOSS_COLOR, BOSS_LIGHT, (255, 255, 255)]
        for offset in (-BOSS_W * 0.30, 0.0, BOSS_W * 0.30):
            self.explode(cx + offset, cy + self.rng.uniform(-10, 10), palette)
        for module in boss.modules:
            if not module.alive:
                continue
            rect = module.rect_at(boss)
            self.explode(rect.centerx, rect.centery,
                         [BOSS_MODULE_COLORS[module.kind],
                          BOSS_LIGHT, (255, 255, 255)])
        self.play("boom")
        self.victory_timer = 1.6
        self.spawn_powerup(self.roll_powerup_kind(), cx, cy)
        self.maybe_celebrate_record()

    def alien_fire_scale(self) -> float:
        """Interval multiplier for ordinary alien fire this wave."""
        scale = SIEGE_FIRE_SCALE if self.wave_script == "siege" else 1.0
        if self.wave_mutator == "overcharge":
            scale *= MUTATOR_OVERCHARGE_FIRE_SCALE
        if self.commander_alive():
            scale *= COMMANDER_AURA_SCALE
        return scale

    def update_alien_fire(self, dt: float) -> None:
        self.fire_timer -= dt
        if self.fire_timer > 0 or len(self.alien_bullets) >= 4:
            return
        interval = max(0.28, self.rng.uniform(0.55, 1.15)
                       - 0.05 * self.wave)
        self.fire_timer = max(0.28, interval * self.alien_fire_scale())

        # Only the front-most alien of a column can shoot.
        columns: dict[int, Alien] = {}
        for a in self.formation_aliens():
            current = columns.get(a.col)
            if current is None or a.y > current.y:
                columns[a.col] = a
        if not columns:
            return      # boss waves have no formation to shoot from
        shooter = self.rng.choice(list(columns.values()))
        speed = ALIEN_BULLET_SPEED
        if self.commander_alive():
            speed *= COMMANDER_BULLET_SCALE
        self.alien_bullets.append(Bullet(
            x=shooter.x + ALIEN_W / 2 - 3,
            y=shooter.y + ALIEN_H,
            vy=speed,
            from_player=False,
        ))

    def update_turrets(self, dt: float) -> None:
        """Telegraph and fire one aimed shot at a time from the turret nest."""
        if self.wave_script != "turret":
            return
        turrets = [a for a in self.formation_aliens() if a.role == "turret"]
        if not turrets:
            return
        charging = [a for a in turrets if a.charge > 0]
        if charging:
            for turret in charging:
                turret.charge = max(0.0, turret.charge - dt)
                if turret.charge <= 0:
                    self.fire_turret(turret)
                    self.turret_timer = (
                        self.rng.uniform(TURRET_FIRE_MIN, TURRET_FIRE_MAX)
                        * TURRET_WAVE_SCALE)
            return
        self.turret_timer -= dt
        if self.turret_timer > 0 or len(self.alien_bullets) >= 4:
            return
        shooter = self.rng.choice(turrets)
        shooter.charge = TURRET_AIM_TIME
        shooter.aim_x = self.player.center_x
        shooter.aim_y = self.player.y + PLAYER_H / 2

    def fire_turret(self, turret: Alien) -> None:
        """Launch the turret's locked-in shot toward where the ship was."""
        sx = turret.x + ALIEN_W / 2
        sy = turret.y + ALIEN_H
        dx = turret.aim_x - sx
        dy = max(1.0, turret.aim_y - sy)
        length = math.hypot(dx, dy)
        self.alien_bullets.append(Bullet(
            x=sx - 3,
            y=sy,
            vx=dx / length * TURRET_BULLET_SPEED,
            vy=dy / length * TURRET_BULLET_SPEED,
            from_player=False,
            kind="turret",
        ))
        self.play("turret")

    def update_bombers(self, dt: float) -> None:
        """Count down each bomber's payload and keep the mine field bounded."""
        if self.wave < BOMBER_START_WAVE:
            return
        for alien in self.formation_aliens():
            if alien.role != "bomber":
                continue
            alien.drop_timer -= dt
            if alien.drop_timer > 0:
                continue
            if len(self.mines) < MINE_MAX:
                self.drop_mine(alien)
            alien.drop_timer = self.rng.uniform(
                BOMBER_DROP_MIN, BOMBER_DROP_MAX)

    def drop_mine(self, alien: Alien) -> None:
        self.mines.append(Mine(
            x=alien.x + ALIEN_W / 2 - MINE_SIZE / 2,
            y=alien.y + ALIEN_H,
        ))
        self.play("mine")

    def update_mines(self, dt: float) -> None:
        """Fall the mines; a bunker hit consumes them with a crater."""
        if not self.mines:
            return
        keep = []
        for mine in self.mines:
            mine.y += mine.vy * dt
            mine.life -= dt
            if mine.life <= 0 or mine.y + MINE_SIZE >= FLOOR_Y:
                self.spawn_mine_pop(mine)
                continue
            if self.damage_shield(mine.rect(), mine.vy, by_player=False):
                self.spawn_mine_pop(mine, sound=False)
                continue
            keep.append(mine)
        self.mines = keep

    def spawn_mine_pop(self, mine: Mine, sound: bool = True) -> None:
        cx = mine.x + MINE_SIZE / 2
        cy = mine.y + MINE_SIZE / 2
        if sound:
            self.play("clank")
        for _ in range(6):
            angle = self.rng.uniform(0.0, math.tau)
            speed = self.rng.uniform(40.0, 160.0)
            life = 0.30
            self.debris.append([cx, cy, math.cos(angle) * speed,
                                math.sin(angle) * speed, life, life,
                                MINE_COLOR, 2])
        self.rings.append([cx, cy, 4.0, 0.22, MINE_COLOR])
        self.flashes.append([cx, cy, 0.08, 0.08, MINE_COLOR, 10.0])

    def update_drifters(self, dt: float) -> None:
        if self.mode == "classic" or not self.avatar_tiles:
            return
        self.drifter_timer = max(0.0, self.drifter_timer - dt)
        # Wave 1 allows one badge, wave 2 two, wave 3 three, and so on; a boss
        # wave keeps just one so the fight stays readable.
        target = 1 if self.boss is not None else max(1, self.wave)
        if len(self.drifters) < target and self.drifter_timer <= 0:
            self.spawn_drifter()
            self.drifter_timer = DRIFTER_RESPAWN

        for d in list(self.drifters):
            d.age += dt
            if d.age >= DRIFTER_LIFE:
                self.expire_drifter(d)
                continue
            size = d.size
            d.x += d.vx * dt
            d.y += d.vy * dt

            # Bounce off the arena edges and keep going.
            if d.x < LEFT_WALL:
                d.x = LEFT_WALL
                d.vx = abs(d.vx)
            elif d.x + size > RIGHT_WALL:
                d.x = RIGHT_WALL - size
                d.vx = -abs(d.vx)
            if d.y < FIELD_TOP:
                d.y = FIELD_TOP
                d.vy = abs(d.vy)
            elif d.y + size > FLOOR_Y:
                d.y = FLOOR_Y - size
                d.vy = -abs(d.vy)

            self.check_drifter_collisions(d)

    def spawn_drifter(self) -> None:
        image, palette = self.rng.choice(self.avatar_tiles)
        size = image.get_width()
        # Keep the spawn band below the formation and above the bunkers, so a
        # hazard never materialises inside something it would instantly eat.
        top = FIELD_TOP + 130
        bottom = max(top, SHIELD_Y - size - 24)

        def blocked(x: float, y: float) -> bool:
            rect = pygame.Rect(int(x), int(y), size, size)
            if rect.colliderect(self.player.rect()):
                return True
            if any(rect.colliderect(s.bounds()) for s in self.shields):
                return True
            return any(rect.colliderect(a.rect()) for a in self.alive_aliens())

        x = y = 0.0
        for _ in range(16):
            x = self.rng.uniform(LEFT_WALL + 8, RIGHT_WALL - size - 8)
            y = self.rng.uniform(top, bottom)
            if not blocked(x, y):
                break

        speed = self.rng.uniform(DRIFTER_SPEED_MIN, DRIFTER_SPEED_MAX)
        angle = self.rng.uniform(math.pi * 0.15, math.pi * 0.85)
        vx = speed * math.cos(angle) * self.rng.choice((-1, 1))
        vy = speed * math.sin(angle) * self.rng.choice((-1, 1))
        self.drifters.append(Drifter(image, palette, x, y, vx, vy))

    def update_ufo(self, dt: float) -> None:
        """Count down to the next saucer, or fly the current one across."""
        ufo = self.ufo
        if ufo is None:
            self.ufo_timer -= dt
            if self.ufo_timer <= 0:
                self.spawn_ufo()
            return
        ufo.x += ufo.vx * dt
        if ufo.x + UFO_W < -8 or ufo.x > WIDTH + 8:
            # It got away: another one is due about UFO_RESPAWN from now.
            self.ufo = None
            self.ufo_timer = UFO_RESPAWN + self.rng.uniform(-3.0, 3.0)

    def spawn_ufo(self) -> None:
        direction = self.rng.choice((-1, 1))
        speed = self.rng.uniform(UFO_SPEED_MIN, UFO_SPEED_MAX)
        self.ufo = Ufo(
            x=-UFO_W if direction > 0 else WIDTH,
            y=UFO_Y,
            vx=speed * direction,
            points=self.rng.choice(UFO_POINTS),
            escort=self.wave_mutator == "convoy",
        )

    def hit_ufo(self) -> None:
        """A player bullet brought the saucer down: pay the table and move on."""
        ufo = self.ufo
        if ufo is None:
            return
        self.ufo = None
        self.ufo_timer = UFO_RESPAWN + self.rng.uniform(-3.0, 3.0)
        self.shots_hit += 1
        points, combo = self.score_kill(ufo.points)
        self.add_shake(SHAKE_UFO)
        label = f"+{points}" + (f"  ×{combo}" if combo > 1 else "")
        self.spawn_popup(ufo.x + UFO_W / 2, ufo.y, label, UFO_LIGHT)
        self.explode(ufo.x + UFO_W / 2, ufo.y + UFO_H / 2,
                     [UFO_COLOR, UFO_LIGHT, (255, 255, 255)], sound="wail")
        if ufo.escort:
            self.spawn_powerup(self.roll_powerup_kind(),
                               ufo.x + UFO_W / 2, ufo.y + UFO_H / 2)
        self.maybe_celebrate_record()

    def maybe_drop_powerup(self, x: float, y: float) -> None:
        """A small share of alien kills leaves a capsule behind."""
        if self.mode == "classic" or self.rng.random() >= POWERUP_DROP_CHANCE:
            return
        self.spawn_powerup(self.roll_powerup_kind(), x, y)

    def roll_powerup_kind(self) -> str:
        """Pick a capsule kind, leaving repair out while bunkers are whole."""
        kinds = list(POWERUP_KINDS)
        weights = list(POWERUP_WEIGHTS)
        if all(shield.alive_cells() >= shield.intact for shield in self.shields):
            weights = [weight if kind != "repair" else 0.0
                       for kind, weight in zip(kinds, weights)]
        return self.rng.choices(kinds, weights=weights, k=1)[0]

    def spawn_powerup(self, kind: str, x: float, y: float) -> None:
        self.powerups.append(PowerUp(
            kind=kind,
            x=clamp(x - POWERUP_SIZE / 2, LEFT_WALL,
                    RIGHT_WALL - POWERUP_SIZE),
            y=y,
        ))

    def update_powerups(self, dt: float) -> None:
        """Fall the capsules and collect the ones the ship touches."""
        keep = []
        player_rect = self.player.rect()
        for powerup in self.powerups:
            powerup.y += powerup.vy * dt
            if powerup.rect().colliderect(player_rect):
                self.apply_powerup(powerup)
                continue
            if powerup.y <= FLOOR_Y:
                keep.append(powerup)
        self.powerups = keep

    def apply_powerup(self, powerup: PowerUp) -> None:
        kind = powerup.kind
        colour = POWERUP_COLORS.get(kind, (255, 255, 255))
        if kind == "rapid":
            self.player.rapid = POWERUP_RAPID_TIME
            text = "RAPID FIRE"
        elif kind == "triple":
            self.player.triple = POWERUP_TRIPLE_TIME
            text = "TRIPLE SHOT"
        else:
            restored = sum(shield.repair() for shield in self.shields)
            # Count the rebuilt cells as deployed, so the run's bunker
            # percentage stays honest.
            self.bunker_cells_total += restored
            text = "BUNKERS REPAIRED" if restored else "BUNKERS INTACT"
        x, y = powerup.x + POWERUP_SIZE / 2, powerup.y
        self.play("power")
        self.spawn_popup(x, y - 5, text, colour)
        self.flashes.append([x, y + POWERUP_SIZE / 2, 0.18, 0.18,
                             colour, 22.0])

    def check_drifter_collisions(self, d: Drifter) -> None:
        """Damage is mutual, but only your bullets and your ship kill a badge.

        Only a player bullet (for points) or a collision with the player can
        take a badge out. Alien fire is swallowed, aliens deflect it unharmed,
        and bunkers lose a bite as the badge ricochets off them.
        """
        rect = d.rect()
        killed = False

        # Your shots destroy it (and pay out).
        keep = []
        for b in self.player_bullets:
            if rect.colliderect(b.sweep_rect()):
                if not killed:
                    killed = True
                    self.shots_hit += 1
                    points, combo = self.score_kill(d.value)
                    label = (f"+{points}"
                             + (f"  ×{combo}" if combo > 1 else ""))
                    self.spawn_popup(d.x + d.size / 2, d.y, label,
                                     (d.palette or [(255, 255, 255)])[0])
            else:
                keep.append(b)
        self.player_bullets = keep

        # Enemy fire is swallowed, but the badge keeps floating.
        self.alien_bullets = [
            b for b in self.alien_bullets
            if not rect.colliderect(b.sweep_rect())
        ]

        # Aliens are solid to the badge: it ricochets off the group it hit
        # without harming them.  Union the touched boxes without collecting
        # them in a list first.
        rect = d.rect()
        group = None
        for a in self.aliens:
            if a.alive:
                box = a.rect()
                if rect.colliderect(box):
                    group = box if group is None else group.union(box)
        if group is not None:
            self._bounce_drifter(d, group)

        # Bunkers take a bite and deflect the badge.
        if self.shields_active:
            rect = d.rect()
            for s in self.shields:
                bounds = s.bounds()
                if bounds.colliderect(rect) and s.erase_rect(rect):
                    self._bounce_drifter(d, bounds)
                    rect = d.rect()

        # Hitting the player kills the player and the badge. Do this last:
        # player_hit() clears all bullets.
        if d.rect().colliderect(self.player.rect()):
            killed = True
            if (self.player.invulnerable <= 0
                    and self.player.dash_time <= 0
                    and self.player.dash_grace <= 0):
                self.player_hit()

        if killed:
            self.destroy_drifter(d)

    def _bounce_drifter(self, d: Drifter, obstacle: pygame.Rect) -> None:
        """Ricochet a badge off `obstacle`, reflecting on the shallower axis."""
        rect = d.rect()
        overlap_x = min(rect.right - obstacle.left, obstacle.right - rect.left)
        overlap_y = min(rect.bottom - obstacle.top, obstacle.bottom - rect.top)
        if overlap_x < overlap_y:
            if rect.centerx < obstacle.centerx:
                d.x = obstacle.left - d.size
                d.vx = -abs(d.vx)
            else:
                d.x = obstacle.right
                d.vx = abs(d.vx)
        else:
            if rect.centery < obstacle.centery:
                d.y = obstacle.top - d.size
                d.vy = -abs(d.vy)
            else:
                d.y = obstacle.bottom
                d.vy = abs(d.vy)
        # Never let a ricochet shove the badge through the arena walls.
        d.x = clamp(d.x, LEFT_WALL, RIGHT_WALL - d.size)
        d.y = clamp(d.y, FIELD_TOP, FLOOR_Y - d.size)

    def destroy_drifter(self, d: Drifter) -> None:
        # The caller pays the points at d.value (the badge's age-based value)
        # in check_drifter_collisions just before calling us, so this is the
        # first chance to celebrate.
        self.maybe_celebrate_record()
        try:
            self.drifters.remove(d)
        except ValueError:
            pass
        self.avatars_killed += 1
        self.add_shake(SHAKE_DRIFTER)
        self.explode(d.x + d.size / 2, d.y + d.size / 2, d.palette)
        self.drifter_timer = DRIFTER_RESPAWN

    def expire_drifter(self, d: Drifter) -> None:
        """A badge that lived its full life pops harmlessly, paying nothing."""
        try:
            self.drifters.remove(d)
        except ValueError:
            pass
        self.play("clank")
        x, y = d.x + d.size / 2, d.y + d.size / 2
        for _ in range(10):
            angle = self.rng.uniform(0.0, math.tau)
            speed = self.rng.uniform(30.0, 130.0)
            life = self.rng.uniform(0.2, 0.5)
            colour = self.rng.choice(d.palette)
            self.debris.append([x, y, math.cos(angle) * speed,
                                math.sin(angle) * speed, life, life,
                                colour, self.rng.choice((2, 3))])
        self.rings.append([x, y, 6.0, 0.34, self.rng.choice(d.palette)])
        self.flashes.append([x, y, 0.16, 0.16,
                             self.rng.choice(d.palette), 16.0])
        self.drifter_timer = DRIFTER_RESPAWN

    def explode(self, x: float, y: float,
                palette: list[tuple[int, int, int]],
                sound: str = "blast") -> None:
        self.play(sound)
        for _ in range(36):
            angle = self.rng.uniform(0.0, math.tau)
            speed = self.rng.uniform(50.0, 330.0)
            life = self.rng.uniform(0.35, 0.85)
            colour = self.rng.choice(palette + [(255, 255, 255)])
            self.debris.append([x, y, math.cos(angle) * speed,
                                math.sin(angle) * speed, life, life,
                                colour, self.rng.choice((2, 3, 3, 4, 5))])
        for _ in range(2):
            colour = self.rng.choice(palette)
            self.rings.append([x, y, 6.0, 0.34, colour])
        self.flashes.append([x, y, 0.10, 0.10, (255, 255, 255), 30.0])
        self.flashes.append([x, y, 0.22, 0.22,
                             self.rng.choice(palette), 22.0])

    def maybe_celebrate_record(self) -> None:
        """One-time fireworks when player-earned points pass the board's best.

        Called only after alien kills and badge payouts, never from the wave
        bonus. Half the surviving formation (floor division, so at least one
        alien stays when two or more remain) pops in its row colour. These
        kills award no score and no shot statistics, and the record boom
        plays once for the whole celebration. An empty board never triggers.
        """
        if (self.record_to_beat <= 0 or self.record_beaten
                or self.score <= self.record_to_beat):
            return
        self.record_beaten = True
        self.record_banner_time = RECORD_BANNER_TIME
        self.record_banner_score = self.score
        self.add_shake(SHAKE_RECORD)
        self.play("record")
        alive = self.alive_aliens()
        for a in self.rng.sample(alive, len(alive) // 2):
            a.alive = False
            cx, cy = a.x + ALIEN_W / 2, a.y + ALIEN_H / 2
            palette = [ROW_COLORS[a.row]]
            for _ in range(16):
                angle = self.rng.uniform(0.0, math.tau)
                speed = self.rng.uniform(50.0, 330.0)
                life = self.rng.uniform(0.35, 0.85)
                colour = self.rng.choice(palette + [(255, 255, 255)])
                self.debris.append([cx, cy, math.cos(angle) * speed,
                                    math.sin(angle) * speed, life, life,
                                    colour, self.rng.choice((2, 3, 3, 4, 5))])
            for _ in range(2):
                self.rings.append([cx, cy, 6.0, 0.34,
                                   self.rng.choice(palette)])
            self.flashes.append([cx, cy, 0.10, 0.10, (255, 255, 255), 30.0])
            self.flashes.append([cx, cy, 0.22, 0.22,
                                 self.rng.choice(palette), 22.0])

    def check_collisions(self) -> None:
        # Player bullets: bunkers first, then the saucer, then aliens.
        surviving = []
        for b in self.player_bullets:
            path = b.sweep_rect()
            if self.damage_shield(path, b.vy, by_player=True):
                continue
            shot_powerup = next(
                (p for p in self.powerups if path.colliderect(p.rect())),
                None)
            if shot_powerup is not None:
                self.powerups = [p for p in self.powerups
                                 if p is not shot_powerup]
                self.apply_powerup(shot_powerup)
                continue
            if (self.boss is not None and self.boss_entry <= 0
                    and path.colliderect(self.boss.rect())):
                module = self.boss_module_at(path)
                if module is not None:
                    self.damage_boss_module(module)
                else:
                    self.damage_boss()
                continue
            if self.ufo is not None and path.colliderect(self.ufo.rect()):
                self.hit_ufo()
                continue
            hit_mine = next(
                (mine for mine in self.mines
                 if path.colliderect(mine.rect())), None)
            if hit_mine is not None:
                self.mines.remove(hit_mine)
                self.shots_hit += 1
                points, combo = self.score_kill(MINE_POINTS)
                self.spawn_mine_pop(hit_mine)
                label = f"+{points}" + (f"  ×{combo}" if combo > 1 else "")
                self.spawn_popup(hit_mine.x + MINE_SIZE / 2,
                                 hit_mine.y, label, MINE_COLOR)
                continue
            hit = None
            # Prefer the topmost invader the shot touches, as the old sorted
            # scan did, without building and sorting a list for every bullet.
            for a in self.aliens:
                if a.alive and path.colliderect(a.rect()):
                    if hit is None or a.y < hit.y:
                        hit = a
            if hit is None:
                surviving.append(b)
            else:
                self.hit_alien(hit)
        self.player_bullets = surviving

        # Alien bullets: bunkers first, then the player.
        player_rect = self.player.rect()
        remaining = []
        for b in self.alien_bullets:
            path = b.sweep_rect()
            if self.damage_shield(path, b.vy, by_player=False):
                continue
            if (not self.invincible
                    and self.player.invulnerable <= 0
                    and self.player.dash_time <= 0
                    and self.player.dash_grace <= 0
                    and path.colliderect(player_rect)):
                self.play("boom")
                self.player_hit()
            else:
                remaining.append(b)
        self.alien_bullets = remaining

        # Mines: dashing through pops them safely; touching one costs a life.
        collided = [mine for mine in self.mines
                    if mine.rect().colliderect(player_rect)]
        if collided:
            if (self.player.dash_time > 0
                    or self.player.dash_grace > 0):
                for mine in collided:
                    self.mines.remove(mine)
                    self.spawn_mine_pop(mine)
            elif not self.invincible and self.player.invulnerable <= 0:
                mine = collided[0]
                self.mines.remove(mine)
                self.spawn_mine_pop(mine)
                self.play("boom")
                self.player_hit()

        # Aliens marching down through a bunker chew a hole in it.  The
        # shields' bounds stay fixed for the whole pass, so build them once
        # instead of recreating four Rects for every alien.  A phased-out
        # bunker is not there to be chewed.
        shield_bounds = ([(s, s.bounds()) for s in self.shields]
                         if self.shields_active else [])
        for a in self.aliens:
            if not a.alive:
                continue
            area = a.rect()
            for s, bounds in shield_bounds:
                if bounds.colliderect(area):
                    s.erase_rect(area)

        self.maybe_celebrate_record()

    def damage_shield(self, rect: pygame.Rect, vy: float,
                      by_player: bool = False) -> bool:
        if not self.shields_active:
            return False
        for s in self.shields:
            cell = s.hit_cell(rect, vy)
            if cell is not None:
                destroyed = s.damage(*cell)
                if by_player:
                    self.bunker_cells_shot += destroyed
                self.play("clank")
                self.spawn_sparks(s.x + cell[1] * s.cell + s.cell / 2,
                                  s.y + cell[0] * s.cell + s.cell / 2)
                return True
        return False

    def hit_alien(self, alien: Alien) -> bool:
        """Damage an alien; return True when this hit destroys it."""
        self.shots_hit += 1
        cx, cy = alien.x + ALIEN_W / 2, alien.y + ALIEN_H / 2
        if alien.armor > 0:
            alien.armor -= 1
            alien.charge = 0.0
            self.play("shield")
            self.spawn_sparks(cx, cy)
            self.rings.append([cx, cy, 5.0, 0.24, SHIELDER_COLOR])
            self.flashes.append([cx, cy, 0.10, 0.10,
                                 SHIELDER_COLOR, 14.0])
            return False
        alien.alive = False
        alien.charge = 0.0
        bonus = 0
        if alien.role == "turret":
            bonus = TURRET_POINTS_BONUS
        elif alien.role == "shielder":
            bonus = SHIELDER_POINTS_BONUS
        elif alien.role == "commander":
            bonus = COMMANDER_POINTS_BONUS
        elif alien.role == "bomber":
            bonus = BOMBER_POINTS_BONUS
        points, combo = self.score_kill(ROW_POINTS[alien.row] + bonus)
        self.play("hit")
        self.spawn_debris(alien)
        label = f"+{points}" + (f"  ×{combo}" if combo > 1 else "")
        if alien.role == "turret":
            colour = TURRET_BULLET_COLOR
        elif alien.role == "shielder":
            colour = SHIELDER_COLOR
        elif alien.role == "commander":
            colour = COMMANDER_COLOR
        elif alien.role == "bomber":
            colour = BOMBER_COLOR
        else:
            colour = ROW_COLORS[alien.row % len(ROW_COLORS)]
        self.spawn_popup(cx, alien.y, label, colour)
        self.maybe_drop_powerup(cx, alien.y)
        return True

    def spawn_debris(self, alien: Alien) -> None:
        cx, cy = alien.x + ALIEN_W / 2, alien.y + ALIEN_H / 2
        if alien.role == "turret":
            palette = (TURRET_BULLET_COLOR, TURRET_CORE_COLOR,
                       (255, 235, 180))
        elif alien.role == "shielder":
            palette = (SHIELDER_COLOR, (225, 252, 255), (255, 230, 160))
        elif alien.role == "commander":
            palette = (COMMANDER_COLOR, (255, 244, 200), (255, 190, 90))
        elif alien.role == "bomber":
            palette = (BOMBER_COLOR, MINE_COLOR, (255, 220, 180))
        else:
            palette = ((255, 230, 160),)
        for i in range(8):
            angle = self.rng.uniform(0, math.tau)
            speed = self.rng.uniform(60, 220)
            life = 0.4
            self.debris.append([cx, cy, math.cos(angle) * speed,
                                math.sin(angle) * speed, life, life,
                                palette[i % len(palette)], 3])

    def register_kill(self) -> int:
        """Extend the kill chain and return its new length."""
        self.combo = (self.combo + 1 if self.combo_time > 0 else 1)
        self.combo_time = COMBO_WINDOW
        self.best_chain = max(self.best_chain, self.combo)
        self.wave_best_chain = max(self.wave_best_chain, self.combo)
        if self.combo >= 2:
            self.play(f"combo{min(8, self.combo)}")
        return self.combo

    def score_scale(self) -> float:
        """OVERCHARGE pays a little more for every chained kill."""
        return (MUTATOR_OVERCHARGE_SCORE_SCALE
                if self.wave_mutator == "overcharge" else 1.0)

    def score_kill(self, base: int) -> tuple[int, int]:
        """Register a kill and award *base* multiplied by the live chain.

        The multiplier is capped so a single long chain cannot run away with
        the leaderboard, and boss payouts remain fixed rather than chained.
        Returns ``(awarded_points, chain_length)``.
        """
        if self.mode == "classic":
            self.score += base
            return base, 1
        combo = self.register_kill()
        multiplier = min(CHAIN_MAX_MULTIPLIER, combo)
        points = int(base * multiplier * self.score_scale() + 0.5)
        self.score += points
        return points, combo

    def spawn_popup(self, x: float, y: float, text: str,
                    colour: tuple[int, int, int]) -> None:
        """A rising score number that fades out where points were earned."""
        self.popups.append([x, y, text, colour, POPUP_LIFE, POPUP_LIFE])

    def spawn_sparks(self, x: float, y: float) -> None:
        for _ in range(4):
            angle = self.rng.uniform(0, math.tau)
            speed = self.rng.uniform(30, 110)
            life = 0.25
            self.debris.append([x, y, math.cos(angle) * speed,
                                math.sin(angle) * speed, life, life,
                                (140, 255, 190), 2])

    def lowest_alien_y(self) -> float:
        lowest = 0.0
        for a in self.aliens:
            if a.alive and not a.diving and a.y > lowest:
                lowest = a.y
        return lowest

    def player_hit(self) -> None:
        if self.invincible:
            return
        # Blow up where the ship actually was before it respawns at centre.
        self.spawn_ship_burst(self.player.center_x, self.player.y + PLAYER_H / 2)
        self.combo = 0
        self.combo_time = 0.0
        self.lives -= 1
        self.add_shake(SHAKE_LIFE_LOST)
        self.alien_bullets.clear()
        self.player_bullets.clear()
        self.mines.clear()
        self.player.x = WIDTH / 2 - PLAYER_W / 2
        self.player.dash_time = 0.0
        self.player.dash_grace = 0.0
        self.player.invulnerable = 1.6
        if self.lives <= 0:
            self.game_over()

    def spawn_ship_burst(self, x: float, y: float) -> None:
        """A compact green-white explosion plus the red edge pulse."""
        self.hurt_flash = HURT_FLASH_TIME
        ship = self.ship_colour()
        palette = (ship, (220, 255, 235), (255, 190, 120))
        for _ in range(18):
            angle = self.rng.uniform(0.0, math.tau)
            speed = self.rng.uniform(40.0, 230.0)
            life = self.rng.uniform(0.28, 0.65)
            self.debris.append([
                x, y, math.cos(angle) * speed, math.sin(angle) * speed,
                life, life, self.rng.choice(palette),
                self.rng.choice((2, 3, 3, 4)),
            ])
        self.rings.append([x, y, 7.0, 0.36, ship])
        self.flashes.append([x, y, 0.12, 0.12, (255, 255, 255), 26.0])
        self.flashes.append([x, y, 0.24, 0.24, ship, 18.0])

    def game_over(self) -> None:
        if self.state == "playing" and not self.invincible:
            self.state = "gameover"
            self.pending_record = True
            self.game_over_time = 0.0
            self.article_input_lock = GAMEOVER_ARTICLE_DELAY
            self.player_bullets.clear()
            self.alien_bullets.clear()
            self.mines.clear()
            for alien in self.aliens:
                alien.charge = 0.0
            self.play("boom")

    def run_stats(self) -> dict[str, float]:
        """Totals that go on the high-score table for the current run."""
        bunker = (100.0 * self.bunker_cells_shot / self.bunker_cells_total
                  if self.bunker_cells_total else 0.0)
        accuracy = (100.0 * self.shots_hit / self.shots_fired
                    if self.shots_fired else 0.0)
        return {
            "bunker": round(clamp(bunker, 0.0, 100.0), 2),
            "accuracy": round(clamp(accuracy, 0.0, 100.0), 2),
            "avatars": self.avatars_killed,
        }

    def run_grade(self) -> str:
        """A letter grade combining score, accuracy, cover and chains."""
        stats = self.run_stats()
        score_part = min(40.0, self.score / 400.0)
        accuracy_part = stats["accuracy"] * 0.20
        bunker_part = (100.0 - stats["bunker"]) * 0.10
        chain_part = min(15.0, self.best_chain * 1.5)
        medal_points = (self.gold_medals * 3
                        + self.silver_medals * 2
                        + self.bronze_medals)
        medal_part = min(15.0, medal_points * 1.5)
        total = score_part + accuracy_part + bunker_part + chain_part + medal_part
        if total >= 85.0:
            return "S"
        if total >= 70.0:
            return "A"
        if total >= 50.0:
            return "B"
        if total >= 30.0:
            return "C"
        return "D"

    def share_text(self) -> str:
        """A compact result line for the clipboard or a chat message."""
        stats = self.run_stats()
        mode = MODE_LABELS.get(self.mode, "STANDARD")
        if self.mode == "daily" and self.daily_key:
            mode += f" {self.daily_key}"
            if not self.daily_available:
                mode += " PRACTICE"
        return (f"SPACE INVADERS · {mode} · {self.score} · "
                f"WAVE {self.wave} · GRADE {self.run_grade()} · "
                f"ACC {stats['accuracy']:.1f}%")

    def score_entry(self) -> dict[str, float | str]:
        stats = self.run_stats()
        return {
            "score": self.score,
            "wave": self.wave,
            "avatars": stats["avatars"],
            "bunker": stats["bunker"],
            "accuracy": stats["accuracy"],
            "grade": self.run_grade(),
        }

    def record_score(self) -> None:
        """Save this run to the leaderboard exactly once."""
        if not self.pending_record:
            return
        self.pending_record = False
        if self.mode == "daily" and not self.daily_available:
            self.last_rank = None
            return
        self.last_rank = self.leaderboard.add(self.score_entry())

    def evaluate_wave(self) -> tuple[str, int, str]:
        """Grade the wave that just ended and return (medal, bonus, detail)."""
        current_cells = sum(s.alive_cells() for s in self.shields)
        lost = max(0, self.wave_start_bunker_cells - current_cells)
        start_cells = max(1, self.wave_start_bunker_cells)
        lost_fraction = lost / start_cells
        lives_lost = max(0, self.wave_start_lives - self.lives)
        if lives_lost == 0 and lost == 0:
            medal = "gold"
        elif (lives_lost == 0
              and lost_fraction <= WAVE_MEDAL_SILVER_LOSS):
            medal = "silver"
        elif lives_lost == 0:
            medal = "bronze"
        else:
            medal = ""
        bonus = WAVE_MEDAL_BONUSES.get(medal, 0)
        shots = self.shots_fired - self.wave_start_shots
        hits = self.shots_hit - self.wave_start_hits
        accuracy = (100.0 * hits / shots) if shots else 100.0
        detail = (f"ACC {accuracy:.0f}%    "
                  f"BEST ×{max(1, self.wave_best_chain)}    "
                  f"{self.wave_elapsed:.1f}s")
        return medal, bonus, detail

    def next_wave(self) -> None:
        medal, bonus, detail = self.evaluate_wave()
        self.last_wave_medal = medal
        self.last_wave_bonus = bonus
        self.last_wave_detail = detail
        if medal == "gold":
            self.gold_medals += 1
        elif medal == "silver":
            self.silver_medals += 1
        elif medal == "bronze":
            self.bronze_medals += 1
        self.wave += 1
        self.score += 100 + bonus
        self.play("wave")
        self.spawn_wave()
        self.begin_wave_intro(cleared=True)

    def await_cover(self, timeout: float = 2.0) -> None:
        """Block until the prefetched cover for the current wave is ready.

        This is only meant for tests; during play the cover swaps in lazily
        via update_feedback so wave transitions never hitch.
        """
        if self.cover_prefetcher is None or not self.cover_pending:
            return
        surf = self.cover_prefetcher.take(block=True, timeout=timeout)
        if surf is not None:
            self.adopt_cover(surf)
            self.cover_pending = False

    def toggle_pause(self) -> None:
        if self.state == "playing":
            self.state = "paused"
        elif self.state == "paused":
            self.state = "playing"

    def toggle_help(self) -> None:
        """Show the controls/power-up card, or return to where it opened."""
        if self.state == "help":
            self.close_help()
        elif self.state in ("title", "playing", "paused", "gameover",
                            "scores"):
            self.help_return_state = self.state
            self.help_page = 0
            self.clear_armed = False
            self.state = "help"

    def cycle_help_page(self, delta: int) -> None:
        if self.state == "help":
            self.help_page = (self.help_page + delta) % len(HELP_PAGES)

    def set_help_page(self, page: int) -> None:
        if self.state == "help" and 0 <= page < len(HELP_PAGES):
            self.help_page = page

    def open_settings(self) -> None:
        if self.state in ("title", "playing", "paused", "gameover", "scores"):
            self.settings_return_state = self.state
            self.settings_index = 0
            self.clear_armed = False
            self.state = "settings"

    def close_settings(self) -> None:
        if self.state == "settings":
            self.state = self.settings_return_state

    def settings_move(self, delta: int) -> None:
        if self.state == "settings":
            self.settings_index = ((self.settings_index + delta)
                                   % len(SETTINGS_ITEMS))

    def adjust_setting(self, delta: int) -> None:
        """Nudge the selected option; every change is persisted by main."""
        if self.state != "settings" or delta == 0:
            return
        key = SETTINGS_ITEMS[self.settings_index]
        if key == "back":
            self.close_settings()
            return
        if key == "shake":
            index = min(range(len(SHAKE_STEPS)),
                        key=lambda i: abs(SHAKE_STEPS[i]
                                          - float(self.settings["shake"])))
            index = max(0, min(len(SHAKE_STEPS) - 1, index + delta))
            self.settings["shake"] = SHAKE_STEPS[index]
        elif key in ("flashes", "colorblind"):
            self.settings[key] = not bool(self.settings[key])
        elif key == "palette":
            options = [p for p in (self.settings.get("unlocked_palettes")
                                   or ["classic"]) if p in SHIP_PALETTES]
            if not options:
                options = ["classic"]
            current = self.settings.get("palette", "classic")
            index = options.index(current) if current in options else 0
            self.settings["palette"] = options[
                (index + delta) % len(options)]
        elif key == "crt_preset":
            current = str(self.settings["crt_preset"])
            index = (CRT_PRESETS.index(current)
                     if current in CRT_PRESETS else 2)
            self.settings["crt_preset"] = CRT_PRESETS[
                (index + delta) % len(CRT_PRESETS)]
        elif key == "crt_intensity":
            value = round(float(self.settings["crt_intensity"]) * 10) / 10
            value = max(0.0, min(1.0, value + delta * 0.1))
            self.settings["crt_intensity"] = round(value, 1)
        self.settings_dirty = True

    def activate_setting(self) -> None:
        key = SETTINGS_ITEMS[self.settings_index]
        if key == "back":
            self.close_settings()
        elif key in ("flashes", "colorblind"):
            self.settings[key] = not bool(self.settings[key])
            self.settings_dirty = True
        else:
            self.adjust_setting(1)

    def toggle_invincible(self) -> bool:
        """Toggle the testing shield; it persists across restarts."""
        self.invincible = not self.invincible
        return self.invincible

    def close_help(self) -> None:
        if self.state == "help":
            self.state = self.help_return_state

    def score_entries(self) -> list[dict[str, float | str]]:
        """Entries for the board currently shown on the score screen."""
        return self.leaderboard.entries_for(
            self.scores_board, self.scores_daily_key)

    def show_scores(self) -> None:
        if self.state in ("title", "paused", "playing", "gameover"):
            self.score_return_state = self.state
            self.scores_board = self.mode
            self.scores_daily_key = self.daily_key
            self.score_scroll = 0
            # Land the table on this run's row instead of always showing the
            # top, so a lower-ranked entry is actually visible when opened.
            entries = self.score_entries()
            if self.state == "gameover" and self.last_rank is not None:
                highest = max(0, len(entries) - LEADERBOARD_ROWS)
                self.score_scroll = int(clamp(
                    self.last_rank - 1 - LEADERBOARD_ROWS // 2,
                    0, highest))
            self.clear_armed = False
            self.state = "scores"

    def cycle_scores_board(self, delta: int) -> None:
        """Switch the score screen between Standard, Daily and Classic."""
        if self.state != "scores" or delta == 0:
            return
        index = MODES.index(self.scores_board)
        self.scores_board = MODES[(index + delta) % len(MODES)]
        self.scores_daily_key = (today_key()
                                 if self.scores_board == "daily" else None)
        self.score_scroll = 0
        self.clear_armed = False

    def close_scores(self) -> None:
        if self.state == "scores":
            self.clear_armed = False
            self.state = self.score_return_state

    def clear_scores(self) -> bool:
        """Erase the viewed board. The first call arms, the second commits."""
        now = pygame.time.get_ticks()
        if self.clear_armed and now < self.clear_hint_until:
            self.clear_armed = False
            self.clear_hint_until = 0
            self.leaderboard.clear_board(self.scores_board,
                                         self.scores_daily_key)
            if (self.scores_board == self.mode
                    and (self.mode != "daily"
                         or self.scores_daily_key == self.daily_key)):
                self.record_to_beat = self.leaderboard.best
                self.record_beaten = False
                self.last_rank = None
            self.score_scroll = 0
            return True
        self.clear_armed = True
        self.clear_hint_until = now + 4000
        return False

    def scroll_scores(self, delta: int) -> None:
        if self.state != "scores":
            return
        highest = max(0, len(self.score_entries()) - LEADERBOARD_ROWS)
        self.score_scroll = int(clamp(self.score_scroll + delta, 0, highest))

    def play(self, name: str) -> None:
        sound = self.sounds.get(name)
        if sound:
            sound.play()

    def _bezel(self, size: tuple[int, int]) -> pygame.Surface:
        """A starfield panel that fills the letterbox around the 4:3 canvas."""
        if getattr(self, "_bezel_key", None) == size:
            return self._bezel_surface
        sw, sh = size
        surf = pygame.Surface(size)
        top, bottom = (6, 8, 20), (20, 13, 36)
        for y in range(0, sh, 6):
            t = y / max(1, sh - 1)
            colour = tuple(int(top[i] + (bottom[i] - top[i]) * t)
                           for i in range(3))
            surf.fill(colour, (0, y, sw, 6))
        # A local RNG keeps the backdrop out of the gameplay seed.
        rng = random.Random(sw * 7919 + sh * 104729)
        for _ in range(max(80, sw * sh // 14000)):
            x, y = rng.randrange(sw), rng.randrange(sh)
            value = rng.randint(28, 82)
            surf.fill((value, value, min(255, value + 24)), (x, y, 1, 1))
        self._bezel_surface = surf
        self._bezel_key = size
        return surf

    def present(self, screen: pygame.Surface) -> None:
        """Blit the fixed 800x600 canvas onto any window/fullscreen size."""
        dx, dy = self.shake_offset()
        sw, sh = screen.get_size()
        if (sw, sh) == (WIDTH, HEIGHT):
            if dx or dy:
                screen.fill((0, 0, 0))
            screen.blit(self.canvas, (dx, dy))
            return
        scale = min(sw / WIDTH, sh / HEIGHT)
        w = max(1, int(WIDTH * scale))
        h = max(1, int(HEIGHT * scale))
        ox = (sw - w) // 2
        oy = (sh - h) // 2
        if ox or oy:
            screen.blit(self._bezel((sw, sh)), (0, 0))
        else:
            screen.fill((0, 0, 0))
        # Reuse the scaled canvas between frames: smoothscale allocates and
        # converts a full surface otherwise, every single frame.
        if self._scaled is None or self._scaled.get_size() != (w, h):
            self._scaled = pygame.Surface((w, h))
        pygame.transform.smoothscale(self.canvas, (w, h), self._scaled)
        screen.blit(self._scaled, (ox + dx, oy + dy))

    def update_effects(self, dt: float) -> None:
        if self.combo_time > 0:
            self.combo_time = max(0.0, self.combo_time - dt)
            if self.combo_time == 0:
                self.combo = 0
        for d in self.debris:
            d[0] += d[2] * dt
            d[1] += d[3] * dt
            d[4] -= dt
        self.debris = [d for d in self.debris if d[4] > 0]
        for ring in self.rings:
            ring[2] += 220.0 * dt
            ring[3] -= dt
        self.rings = [r for r in self.rings if r[3] > 0]
        for flash in self.flashes:
            flash[2] -= dt
        self.flashes = [f for f in self.flashes if f[2] > 0]
