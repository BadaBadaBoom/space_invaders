"""Playfield, HUD, leaderboard, and overlay rendering."""

from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from config import (
    ALIEN_BULLET_COLOR,
    ALIEN_H,
    ALIEN_W,
    BG_BOTTOM,
    BG_TOP,
    BOSS_BULLET_COLOR,
    BOSS_COLOR,
    BOSS_DARK,
    BOSS_EVERY,
    BOSS_H,
    BOSS_LABELS,
    BOSS_LIGHT,
    BOSS_MODULE_COLORS,
    BOSS_MODULE_LABELS,
    BOSS_MODULE_LAYOUTS,
    BOSS_MODULE_PLURALS,
    BOSS_W,
    BOMBER_COLOR,
    BOMBER_WARN_TIME,
    CHAIN_MAX_MULTIPLIER,
    CLASSIC_GREEN,
    CLASSIC_WHITE,
    COLS,
    COLORBLIND_ALIEN_BULLET,
    COLORBLIND_PLAYER_BULLET,
    COMBO_WINDOW,
    COMMANDER_COLOR,
    COVER_FADE_TIME,
    DASH_COOLDOWN,
    DASH_TIME,
    DREAD_BULLET_COLOR,
    DREAD_COLOR,
    DREAD_CORE,
    DREAD_DARK,
    DREAD_LIGHT,
    FIELD_TOP,
    FLOOR_Y,
    GAMEOVER_FADE,
    GRADE_COLORS,
    GRADE_STARS,
    HEIGHT,
    HELP_PAGES,
    HIVE_BULLET_COLOR,
    HIVE_COLOR,
    HIVE_DARK,
    HIVE_LIGHT,
    HIVE_SAC_COLOR,
    HURT_FLASH_TIME,
    LEADERBOARD_ROWS,
    LEFT_WALL,
    MINE_COLOR,
    MUZZLE_FLASH_TIME,
    MUTATOR_LABELS,
    OVERLAY_DIM,
    PLAYER_BULLET_COLOR,
    PLAYER_COLOR,
    PLAYER_H,
    PLAYER_W,
    POPUP_RISE,
    POWERUP_COLORS,
    POWERUP_KINDS,
    POWERUP_RAPID_TIME,
    POWERUP_SIZE,
    POWERUP_TRIPLE_TIME,
    RECORD_BANNER_SCROLL,
    RECORD_BANNER_TIME,
    RIGHT_WALL,
    ROW_COLORS,
    ROWS,
    SCORES_DIM,
    SHIELD_TOP_COLOR,
    SHIELDER_COLOR,
    SHIP_PALETTE_LABELS,
    SHIP_PALETTES,
    SHAKE_BANNER,
    SHAKE_DECAY,
    SHAKE_MAX,
    TURRET_AIM_TIME,
    TURRET_BULLET_COLOR,
    TURRET_CORE_COLOR,
    UFO_COLOR,
    UFO_H,
    UFO_LIGHT,
    UFO_W,
    UI_COLOR,
    UI_DIM,
    UI_RECORD,
    WAVE_SCRIPT_SHORT,
    WIDTH,
)
from entities import Alien
from modes import MODE_LABELS
from profile import ACHIEVEMENTS
from settings import CRT_PRESETS, SETTINGS_ITEMS, SETTINGS_LABELS

_ELLIPSIS = "…"

# Original 1978 invader bitmaps, one row per string, in the arcade's two
# animation frames. Classic mode paints these at a 3x nearest-neighbour scale.
_CLASSIC_INVADERS = {
    "squid": (
        ("...##...", "..####..", ".######.", "##.##.##",
         "########", "..#..#..", ".#.##.#.", "#.#..#.#"),
        ("...##...", "..####..", ".######.", "##.##.##",
         "########", "..#..#..", "#.#..#.#", ".#.##.#."),
    ),
    "crab": (
        ("..#.....#..", "...#...#...", "..#######..", ".##.###.##.",
         "###########", "#.#######.#", "#.#.....#.#", "...##.##..."),
        ("..#.....#..", "#..#...#..#", "#.#######.#", "###.###.###",
         ".#########.", "..#######..", "..#.....#..", "##.......##"),
    ),
    "octopus": (
        ("....####....", ".##########.", "############", "###..##..###",
         "############", "...##..##...", "..##.##.##..", "##........##"),
        ("....####....", ".##########.", "############", "###..##..###",
         "############", "...##..##...", "..##.##.##..", "...##..##..."),
    ),
}

# The arcade cannon: a narrow barrel over a solid green base.
_CLASSIC_CANNON = (
    "......#......",
    ".....###.....",
    ".....###.....",
    ".###########.",
    "#############",
    "#############",
    "#############",
    "#############",
)

# Mode tags on the mixed Daily table.
_SCORE_MODE_COLORS = {
    "standard": (140, 220, 255),
    "classic": CLASSIC_GREEN,
}


@dataclass(frozen=True)
class AlienLook:
    """One wave's take on the invader silhouette.

    Every field is an index into a small drawing variation, so the whole
    fleet shares a look for the wave while each wave looks a little different.
    """
    antenna: int = 0     # 0 pods, 1 horns, 2 crest, 3 fins
    eyes: int = 0        # 0 squares, 1 visor, 2 dots, 3 mono-eye
    legs: int = 0        # 0 wide, 1 narrow, 2 pointed
    roundness: int = 4   # body corner radius
    stripe: bool = False


DEFAULT_LOOK = AlienLook()
_LOOK_CACHE: dict[int, AlienLook] = {}


def alien_look(wave: int) -> AlienLook:
    """Per-wave look with no feature repeated two waves running.

    Wave 1 is the classic silhouette, and each following wave advances every
    feature independently, so the fleet changes a little every time without
    ever drifting far from a recognizable invader.
    """
    look = _LOOK_CACHE.get(wave)
    if look is None:
        step = wave - 1
        look = AlienLook(
            antenna=step % 4,
            eyes=(step * 3) % 4,
            legs=(step * 2) % 3,
            roundness=(4, 6, 1)[step % 3],
            stripe=step % 5 == 4,
        )
        _LOOK_CACHE[wave] = look
    return look


def wrap_text(font: pygame.font.Font, text: str, width: int,
              max_lines: int) -> list[str]:
    """Greedily wrap *text* into at most *max_lines* lines no wider than
    *width*, measuring with ``font.size``.

    Words longer than the box are split by character so nothing clips.  If
    the content needs more than *max_lines* lines the result is truncated and
    the final line is trimmed and suffixed with an ellipsis.
    """
    words = str(text).split()
    lines: list[str] = []
    line = ""

    def fits(value: str) -> bool:
        return font.size(value)[0] <= width

    for word in words:
        candidate = f"{line} {word}" if line else word
        if fits(candidate):
            line = candidate
            continue
        if line:
            lines.append(line)
            line = ""
        if fits(word):
            line = word
            continue
        # A single word wider than the box: hard-wrap it by character.
        chunk = ""
        for char in word:
            if chunk and not fits(chunk + char):
                lines.append(chunk)
                chunk = ""
            chunk += char
        line = chunk
    if line:
        lines.append(line)

    if len(lines) <= max_lines:
        return lines

    kept = lines[:max_lines]
    last = kept[-1]
    while last and not fits(last + _ELLIPSIS):
        last = last[:-1]
    kept[-1] = last.rstrip() + _ELLIPSIS
    return kept


class RenderMixin:
    # -- cached paint helpers --------------------------------------------- #

    def text(self, font: pygame.font.Font, text: str,
             colour: tuple[int, int, int]) -> pygame.Surface:
        """Render *text* once and reuse it while the label is unchanged.

        Menus and the HUD redraw the same short strings every frame, and a
        FreeType render costs far more than the dict lookup that replaces it.
        """
        key = (id(font), text, colour)
        cache = self._text_cache
        surface = cache.get(key)
        if surface is None:
            surface = font.render(text, True, colour)
            if len(cache) >= 256:
                cache.clear()
            cache[key] = surface
        return surface

    def ship_colour(self) -> tuple[int, int, int]:
        """The selected cosmetic ship palette colour."""
        if getattr(self, "mode", "standard") == "classic":
            return CLASSIC_GREEN
        palette = str(getattr(self, "settings", {}).get("palette", "classic"))
        return SHIP_PALETTES.get(palette, PLAYER_COLOR)

    def _star_points(self, cx: float, cy: float,
                     radius: float) -> list[tuple[float, float]]:
        points = []
        for step in range(10):
            angle = -math.pi / 2 + step * math.pi / 5
            r = radius if step % 2 == 0 else radius * 0.42
            points.append((cx + math.cos(angle) * r,
                           cy + math.sin(angle) * r))
        return points

    def grade_rating(self, grade: str, star_size: int = 8) -> pygame.Surface:
        """A cached five-star rank display: D=1 through S=5."""
        grade = grade if grade in GRADE_COLORS else ""
        key = (grade, star_size)
        cache = getattr(self, "_grade_ratings", None)
        if cache is None:
            cache = {}
            self._grade_ratings = cache
        rating = cache.get(key)
        if rating is not None:
            return rating

        gap = max(1, star_size // 4)
        width = 5 * star_size + 4 * gap
        rating = pygame.Surface((width, star_size), pygame.SRCALPHA)
        filled = GRADE_STARS.get(grade, 0)
        colour = GRADE_COLORS.get(grade, (120, 126, 148))
        for i in range(5):
            cx = star_size // 2 + i * (star_size + gap)
            cy = star_size // 2
            points = self._star_points(cx, cy, star_size * 0.48)
            if i < filled:
                pygame.draw.polygon(rating, colour, points)
            else:
                pygame.draw.polygon(rating, (52, 56, 78), points, 1)
        cache[key] = rating
        return rating

    def _shade(self, alpha: int) -> pygame.Surface:
        """A full-screen dimming layer, built once per alpha level."""
        shade = self._shade_cache.get(alpha)
        if shade is None:
            shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            shade.fill((6, 8, 20, alpha))
            self._shade_cache[alpha] = shade
        return shade

    def _gradient(self) -> pygame.Surface:
        """The dark sky band behind the covers, painted once."""
        gradient = self._bg_gradient
        if gradient is None:
            gradient = pygame.Surface((WIDTH, HEIGHT))
            for y in range(0, HEIGHT, 6):
                t = y / HEIGHT
                colour = tuple(int(BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * t)
                               for i in range(3))
                gradient.fill(colour, (0, y, WIDTH, 6))
            self._bg_gradient = gradient
        return gradient

    def _backdrop(self, cover: pygame.Surface) -> pygame.Surface:
        """Gradient composited under *cover*, cached until the cover changes.

        Covers carry a global alpha, so blitting one straight onto the canvas
        every frame forces pygame down its per-pixel blend path.  Baking the
        composite once turns that into a plain opaque blit for every frame of
        the wave.
        """
        key = id(cover)
        cache = self._bg_composites
        entry = cache.get(key)
        if entry is not None and entry[0] is cover:
            return entry[1]
        backdrop = self._gradient().copy()
        backdrop.blit(cover, (0, 0))
        # Keep only the active cover and the one fading out behind it; the
        # stored surface keeps its id from being reused while cached.
        cache[key] = (cover, backdrop)
        if len(cache) > 2:
            cache.pop(next(iter(cache)))
        return backdrop

    # -- backdrop transitions --------------------------------------------- #

    def adopt_cover(self, new_bg: pygame.Surface) -> None:
        """Swap in a prefetched cover with a crossfade from the old one."""
        if new_bg is None:
            return
        if self.pulp_bg is not None and new_bg is not self.pulp_bg:
            self._bg_prev = self.pulp_bg
            self._bg_fade = 0.0
        self.pulp_bg = new_bg

    # -- screen shake ------------------------------------------------------ #

    def add_shake(self, strength: float) -> None:
        """Kick the screen; overlapping shakes stack up to SHAKE_MAX pixels."""
        strength *= float(getattr(self, "settings", {}).get("shake", 1.0))
        if strength <= 0:
            return
        self.shake_energy = min(SHAKE_MAX, self.shake_energy + strength)
        # Restart the wave so the kick lands at full displacement this frame
        # instead of starting wherever the previous one happened to be.
        self.shake_phase = 0.0

    def update_feedback(self, dt: float) -> None:
        """Settle shake and score popups even while the sim is paused or over."""
        # If the current wave's cover was not ready at spawn_wave(), adopt it
        # as soon as it lands.  Only one adoption per wave: take() starts the
        # next wave's render, which must not be consumed until that wave begins.
        prefetcher = getattr(self, "cover_prefetcher", None)
        if prefetcher is not None and getattr(self, "cover_pending", False):
            new_bg = prefetcher.take(block=False, start_next=False)
            if new_bg is not None:
                self.adopt_cover(new_bg)
                self.cover_pending = False
                if self.wave_intro_time > 0:
                    prefetcher.start_next()
        if getattr(self, "_bg_prev", None) is not None:
            self._bg_fade = min(1.0, getattr(self, "_bg_fade", 1.0)
                                + dt / COVER_FADE_TIME)
            if self._bg_fade >= 1.0:
                self._bg_prev = None
        self.shake_phase += dt
        if self.shake_energy > 0.0:
            self.shake_energy *= math.exp(-dt / SHAKE_DECAY)
            if self.shake_energy < 0.1:
                self.shake_energy = 0.0
        for popup in self.popups:
            popup[1] -= POPUP_RISE * dt
            popup[4] -= dt
        self.popups = [p for p in self.popups if p[4] > 0]
        self.record_banner_time = max(0.0, self.record_banner_time - dt)
        if self.record_banner_time > 0:
            # Keep the view jolting for the whole marquee, not just the hit.
            self.shake_energy = max(self.shake_energy, SHAKE_BANNER)
        self.hurt_flash = max(0.0, getattr(self, "hurt_flash", 0.0) - dt)
        self.article_input_lock = max(0.0,
                                      getattr(self, "article_input_lock", 0.0)
                                      - dt)
        if self.state == "gameover":
            self.game_over_time = min(GAMEOVER_FADE,
                                      getattr(self, "game_over_time", 0.0) + dt)
        else:
            self.game_over_time = 0.0
        if self.state == "playing" and self.wave_intro_time > 0:
            self.wave_intro_time = max(0.0, self.wave_intro_time - dt)
            if self.wave_intro_time == 0 and self.wave_intro_bonus:
                self.spawn_popup(WIDTH / 2, HEIGHT / 2 + 74,
                                 f"+{self.wave_intro_bonus}",
                                 (255, 220, 120))
                self.wave_intro_bonus = 0

    def shake_offset(self) -> tuple[int, int]:
        """Current whole-canvas offset in pixels, or (0, 0) when settled."""
        amplitude = self.shake_energy * 0.8
        if amplitude < 0.5:
            return 0, 0
        phase = self.shake_phase
        # Two incommensurate frequencies around 9-13 Hz: fast enough to read as
        # a jolt, slow enough that consecutive frames still cohere.
        return (round(math.cos(phase * 57.0) * amplitude),
                round(math.sin(phase * 83.0 + 1.3) * amplitude))

    def draw_hurt_flash(self, surface: pygame.Surface) -> None:
        """A red edge pulse after the ship is hit, strongest at impact."""
        strength = getattr(self, "hurt_flash", 0.0) / HURT_FLASH_TIME
        if strength <= 0.0:
            return
        vignette = getattr(self, "_hurt_vignette", None)
        if vignette is None:
            vignette = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            depth = 42
            for i in range(depth):
                alpha = int(96 * (1.0 - i / depth) ** 2)
                if alpha <= 0:
                    continue
                pygame.draw.rect(vignette, (255, 38, 72, alpha),
                                 (i, i, WIDTH - i * 2, HEIGHT - i * 2),
                                 width=1)
            self._hurt_vignette = vignette
        vignette.set_alpha(int(255 * min(1.0, strength)))
        surface.blit(vignette, (0, 0))
        vignette.set_alpha(255)

    def draw_wave_intro(self, surface: pygame.Surface) -> None:
        """A short card between waves, also acting as the boss warning."""
        if self.state != "playing":
            return
        remaining = getattr(self, "wave_intro_time", 0.0)
        total = getattr(self, "wave_intro_total", 0.0)
        if remaining <= 0 or total <= 0:
            return
        elapsed = total - remaining
        fade = min(1.0, elapsed / 0.16, remaining / 0.24)
        alpha = int(255 * max(0.0, fade))
        detail = getattr(self, "wave_intro_detail", "")
        band_h = 112 if detail else 96
        top = HEIGHT // 2 - band_h // 2
        band = pygame.Surface((WIDTH, band_h), pygame.SRCALPHA)
        band.fill((8, 10, 24, int(190 * fade)))
        surface.blit(band, (0, top))

        boss = getattr(self, "wave_intro_boss", False)
        accent = (255, 120, 150) if boss else (255, 220, 120)
        line = pygame.Surface((WIDTH, 2), pygame.SRCALPHA)
        line.fill((*accent, int(180 * fade)))
        surface.blit(line, (0, top))
        surface.blit(line, (0, top + band_h - 2))

        title = self.font_big.render(self.wave_intro_title, True,
                                     (255, 255, 255) if not boss else accent)
        title.set_alpha(alpha)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2,
                             top + 14))
        subtitle = self.font_small.render(self.wave_intro_subtitle, True,
                                          accent)
        subtitle.set_alpha(alpha)
        surface.blit(subtitle, (WIDTH // 2 - subtitle.get_width() // 2,
                                top + 68))
        if detail:
            line = self.font_tiny.render(detail, True, UI_DIM)
            line.set_alpha(alpha)
            surface.blit(line, (WIDTH // 2 - line.get_width() // 2,
                                top + 90))

    def draw(self, surface: pygame.Surface) -> None:
        self.draw_background(surface)
        self.draw_walls(surface)
        if self.state not in ("title", "scores"):
            self.draw_aliens(surface)
            self.draw_ufo(surface)
            self.draw_boss(surface)
            self.draw_shields(surface)
            self.draw_mines(surface)
            self.draw_drifters(surface)
            self.draw_bullets(surface)
            self.draw_powerups(surface)
            self.draw_player(surface)
            self.draw_turret_targets(surface)
            self.draw_debris(surface)
            self.draw_popups(surface)
            self.draw_hud(surface)
        self.draw_hurt_flash(surface)
        self.draw_overlay(surface)
        self.draw_wave_intro(surface)
        self.draw_record_banner(surface)

    def draw_background(self, surface: pygame.Surface) -> None:
        cover = self.pulp_bg
        previous = getattr(self, "_bg_prev", None)
        fade = getattr(self, "_bg_fade", 1.0)
        if cover is None:
            surface.blit(self._gradient(), (0, 0))
        elif previous is not None and fade < 1.0:
            # The old cover is already fully baked; only the incoming one
            # still needs its alpha scaled for the crossfade.
            surface.blit(self._backdrop(previous), (0, 0))
            stored_alpha = cover.get_alpha()
            base_alpha = 255 if stored_alpha is None else stored_alpha
            cover.set_alpha(int(base_alpha * fade))
            surface.blit(cover, (0, 0))
            cover.set_alpha(stored_alpha)
        else:
            surface.blit(self._backdrop(cover), (0, 0))
        ticks = pygame.time.get_ticks() / 900
        for x, y, size, speed in self.stars:
            twinkle = 90 + int(80 * (0.5 + 0.5 * math.sin(ticks + speed)))
            pygame.draw.rect(surface, (twinkle, twinkle, twinkle + 40),
                             (x, y, size, size))

    def draw_walls(self, surface: pygame.Surface) -> None:
        for x in (LEFT_WALL, RIGHT_WALL):
            pygame.draw.line(surface, (45, 55, 95), (x, FIELD_TOP), (x, FLOOR_Y), 2)
        pygame.draw.line(surface, (45, 55, 95), (LEFT_WALL, FLOOR_Y),
                         (RIGHT_WALL, FLOOR_Y), 2)

    def draw_aliens(self, surface: pygame.Surface) -> None:
        frame = int(self.alien_anim) % 2
        look = alien_look(getattr(self, "wave", 1))
        classic = getattr(self, "mode", "standard") == "classic"
        for a in self.aliens:
            if not a.alive:
                continue
            x, y = int(a.x), int(a.y)
            if classic:
                sprite = self.classic_invader_sprite(a.row, frame)
                surface.blit(sprite, (
                    x + (ALIEN_W - sprite.get_width()) // 2, y))
                continue
            color = ROW_COLORS[a.row % len(ROW_COLORS)]
            if a.diving:
                self.draw_dive_flame(surface, a, x, y)
            self.draw_alien_sprite(surface, x, y, color, frame, look)
            if a.role == "shielder" and a.armor > 0:
                self.draw_shielder_plate(surface, x, y)
            elif a.role == "turret":
                self.draw_turret_marker(surface, a, x, y)
            elif a.role == "commander":
                self.draw_commander_marker(surface, x, y)
            elif a.role == "bomber":
                self.draw_bomber_marker(surface, a, x, y)

    def draw_shielder_plate(self, surface: pygame.Surface,
                            x: int, y: int) -> None:
        """A bright frontal frame that visibly dies with the shield."""
        base = y + ALIEN_H - 1
        pygame.draw.line(surface, SHIELDER_COLOR,
                         (x + 2, base - 8), (x + 2, base), 2)
        pygame.draw.line(surface, SHIELDER_COLOR,
                         (x + ALIEN_W - 2, base - 8),
                         (x + ALIEN_W - 2, base), 2)
        pygame.draw.line(surface, SHIELDER_COLOR,
                         (x + 2, base), (x + ALIEN_W - 2, base), 2)
        pygame.draw.line(surface, (226, 252, 255),
                         (x + 6, base - 1), (x + ALIEN_W - 6, base - 1), 1)

    def draw_turret_marker(self, surface: pygame.Surface, alien: Alien,
                           x: int, y: int) -> None:
        """Corner brackets mark a turret; a hot outline shows it is charging."""
        if alien.charge <= 0:
            self._turret_brackets(surface, x, y, TURRET_BULLET_COLOR)
            return
        progress = 1.0 - max(0.0, alien.charge) / TURRET_AIM_TIME
        colour = (255, int(162 + 62 * progress), int(84 + 58 * progress))
        pygame.draw.rect(surface, colour,
                         (x - 3, y - 3, ALIEN_W + 6, ALIEN_H + 6), 2,
                         border_radius=6)
        pygame.draw.circle(surface, TURRET_CORE_COLOR,
                           (x + ALIEN_W // 2, y + ALIEN_H // 2), 2)

    def _turret_brackets(self, surface: pygame.Surface, x: int, y: int,
                         colour: tuple[int, int, int]) -> None:
        """Four short L-corners: a quiet role tag readable at 34 x 24."""
        left, right = x - 2, x + ALIEN_W + 1
        top, bottom = y - 2, y + ALIEN_H + 1
        arm = 5
        for px, py, dx, dy in (
            (left, top, 1, 1),
            (right, top, -1, 1),
            (left, bottom, 1, -1),
            (right, bottom, -1, -1),
        ):
            pygame.draw.line(surface, colour, (px, py), (px + dx * arm, py), 1)
            pygame.draw.line(surface, colour, (px, py), (px, py + dy * arm), 1)

    def draw_commander_marker(self, surface: pygame.Surface,
                              x: int, y: int) -> None:
        """A pulsing crown marks the alien feeding the formation's aura."""
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 180.0)
        colour = (255, int(188 + 55 * pulse), 92)
        pygame.draw.polygon(surface, colour, (
            (x + 9, y - 2), (x + 9, y - 7), (x + 13, y - 4),
            (x + 17, y - 9), (x + 21, y - 4), (x + 25, y - 7),
            (x + 25, y - 2)))
        pygame.draw.line(surface, COMMANDER_COLOR,
                         (x + 3, y + ALIEN_H + 1),
                         (x + ALIEN_W - 3, y + ALIEN_H + 1), 1)

    def draw_bomber_marker(self, surface: pygame.Surface, alien: Alien,
                           x: int, y: int) -> None:
        """Three bomb-bay lights, with a blink before the payload drops."""
        base = y + ALIEN_H - 2
        for dx in (-7, 0, 7):
            pygame.draw.circle(surface, BOMBER_COLOR,
                               (x + ALIEN_W // 2 + dx, base), 2)
        if (not alien.diving and alien.drop_timer < BOMBER_WARN_TIME
                and int(pygame.time.get_ticks() / 90) % 2):
            pygame.draw.polygon(surface, BOMBER_COLOR, (
                (x + 14, y + ALIEN_H + 2),
                (x + 20, y + ALIEN_H + 2),
                (x + 17, y + ALIEN_H + 7)))

    def draw_mines(self, surface: pygame.Surface) -> None:
        """Spiked, slowly blinking mines with a hot core."""
        tick = pygame.time.get_ticks()
        for mine in getattr(self, "mines", ()):
            rect = mine.rect()
            cx, cy = rect.centerx, rect.centery
            body = max(4, rect.w // 2 - 2)
            for i in range(8):
                angle = i * math.tau / 8.0 + tick / 900.0
                inner = body - 1
                outer = rect.w // 2
                pygame.draw.line(
                    surface, MINE_COLOR,
                    (cx + math.cos(angle) * inner,
                     cy + math.sin(angle) * inner),
                    (cx + math.cos(angle) * outer,
                     cy + math.sin(angle) * outer), 1)
            pygame.draw.circle(surface, (28, 14, 24), (cx, cy), body)
            pygame.draw.circle(surface, MINE_COLOR, (cx, cy), body, 1)
            pulse = 0.5 + 0.5 * math.sin(tick / 120.0 + mine.x * 0.05)
            pygame.draw.circle(surface,
                               (255, int(96 + 120 * pulse), 82),
                               (cx, cy), 2)

    def draw_turret_targets(self, surface: pygame.Surface) -> None:
        """Charging turrets mark the locked point over the ship."""
        for alien in self.aliens:
            if not alien.alive or alien.role != "turret" or alien.charge <= 0:
                continue
            progress = 1.0 - max(0.0, alien.charge) / TURRET_AIM_TIME
            tx, ty = int(alien.aim_x), int(alien.aim_y)
            arm = 6 + int(5 * progress)
            colour = TURRET_BULLET_COLOR
            pygame.draw.circle(surface, colour, (tx, ty), arm, 1)
            pygame.draw.line(surface, colour,
                             (tx - arm - 4, ty), (tx - arm + 1, ty), 1)
            pygame.draw.line(surface, colour,
                             (tx + arm - 1, ty), (tx + arm + 4, ty), 1)
            pygame.draw.line(surface, colour,
                             (tx, ty - arm - 4), (tx, ty - arm + 1), 1)
            pygame.draw.line(surface, colour,
                             (tx, ty + arm - 1), (tx, ty + arm + 4), 1)
            pygame.draw.circle(surface, TURRET_CORE_COLOR, (tx, ty), 2)

    def draw_dive_flame(self, surface: pygame.Surface, alien: Alien,
                        x: int, y: int) -> None:
        """A layered exhaust plume streaming out behind a dive-bomber."""
        speed = math.hypot(alien.vx, alien.vy)
        if speed < 1e-3:
            return
        dx, dy = alien.vx / speed, alien.vy / speed
        px, py = -dy, dx
        cx = x + ALIEN_W / 2
        cy = y + ALIEN_H / 2
        # Leave from the tail rather than the middle of the sprite.
        bx = cx - dx * ALIEN_H * 0.45
        by = cy - dy * ALIEN_H * 0.45
        tick = pygame.time.get_ticks() * 0.02
        flicker = 0.88 + 0.12 * math.sin(tick + alien.x)
        sway = math.sin(tick * 1.7 + alien.y) * 2.2

        length = 24.0 + speed * 0.055
        layers = (
            (1.00, 8.0, (255, 108, 40)),
            (0.68, 5.5, (255, 176, 72)),
            (0.38, 3.0, (255, 242, 190)),
        )
        for scale, half, colour in layers:
            reach = length * flicker * scale
            tip_x = bx - dx * reach + px * sway
            tip_y = by - dy * reach + py * sway
            mid_x = bx - dx * reach * 0.45
            mid_y = by - dy * reach * 0.45
            wing = half * 1.3
            pygame.draw.polygon(surface, colour, (
                (int(bx + px * half), int(by + py * half)),
                (int(mid_x + px * wing), int(mid_y + py * wing)),
                (int(tip_x), int(tip_y)),
                (int(mid_x - px * wing), int(mid_y - py * wing)),
                (int(bx - px * half), int(by - py * half)),
            ))

    def _pixel_art(self, rows: tuple[str, ...], pixel: int,
                   colour: tuple[int, int, int]) -> pygame.Surface:
        """Paint a bitmap at an integer scale with hard pixel edges."""
        surface = pygame.Surface((len(rows[0]) * pixel,
                                  len(rows) * pixel), pygame.SRCALPHA)
        for row, line in enumerate(rows):
            for col, cell in enumerate(line):
                if cell == "#":
                    pygame.draw.rect(surface, colour,
                                     (col * pixel, row * pixel,
                                      pixel, pixel))
        return surface

    def classic_invader_sprite(self, row: int,
                               frame: int) -> pygame.Surface:
        """The 1978 squid/crab/octopus for a formation row, cached."""
        kind = ("squid" if row <= 0 else
                "crab" if row <= 2 else "octopus")
        frame %= 2
        key = (kind, frame)
        cache = getattr(self, "_classic_invader_sprites", None)
        if cache is None:
            cache = {}
            self._classic_invader_sprites = cache
        sprite = cache.get(key)
        if sprite is None:
            sprite = self._pixel_art(_CLASSIC_INVADERS[kind][frame], 3,
                                     CLASSIC_WHITE)
            cache[key] = sprite
        return sprite

    def arcade_cannon_sprite(self) -> pygame.Surface:
        """The original green arcade cannon, cached."""
        sprite = getattr(self, "_arcade_cannon_sprite", None)
        if sprite is None:
            sprite = self._pixel_art(_CLASSIC_CANNON, 3, CLASSIC_GREEN)
            self._arcade_cannon_sprite = sprite
        return sprite

    def alien_sprite(self, color: tuple[int, int, int], frame: int,
                     look: AlienLook) -> pygame.Surface:
        """A pre-painted invader, cached by wave look, frame, and row colour."""
        key = (color, frame, look)
        cache = self._alien_sprites
        sprite = cache.get(key)
        if sprite is None:
            # Headgear reaches two pixels above the sprite box and the widest
            # leg pose one pixel below it, so include that full paint area.
            sprite = pygame.Surface((ALIEN_W, ALIEN_H + 3), pygame.SRCALPHA)
            self._paint_alien_sprite(sprite, 0, 2, color, frame, look)
            if len(cache) >= 48:
                cache.clear()
            cache[key] = sprite
        return sprite

    def draw_alien_sprite(self, surface: pygame.Surface, x: int, y: int,
                          color: tuple[int, int, int], frame: int,
                          look: AlienLook | None = None) -> None:
        look = look or DEFAULT_LOOK
        surface.blit(self.alien_sprite(color, frame, look), (x, y - 2))

    def _paint_alien_sprite(self, surface: pygame.Surface, x: int, y: int,
                            color: tuple[int, int, int], frame: int,
                            look: AlienLook) -> None:
        w, h = ALIEN_W, ALIEN_H
        dark = (20, 20, 35)
        body = pygame.Rect(x + 4, y + 2, w - 8, h - 10)
        pygame.draw.rect(surface, color, body, border_radius=look.roundness)

        # Headgear.
        if look.antenna == 0:      # twin pods
            pygame.draw.rect(surface, color, (x + 2, y, 6, 6), border_radius=2)
            pygame.draw.rect(surface, color, (x + w - 8, y, 6, 6), border_radius=2)
        elif look.antenna == 1:    # swept horns
            pygame.draw.polygon(surface, color,
                                ((x + 5, y + 5), (x + 1, y - 2), (x + 11, y + 1)))
            pygame.draw.polygon(surface, color,
                                ((x + w - 5, y + 5), (x + w - 1, y - 2),
                                 (x + w - 11, y + 1)))
        elif look.antenna == 2:    # single crest
            pygame.draw.rect(surface, color, (x + 12, y - 2, 10, 8),
                             border_radius=4)
        else:                      # side fins
            pygame.draw.rect(surface, color, (x, y + 7, 4, 9), border_radius=1)
            pygame.draw.rect(surface, color, (x + w - 4, y + 7, 4, 9), border_radius=1)

        # Eyes.
        if look.eyes == 0:
            pygame.draw.rect(surface, dark, (x + 10, y + 8, 4, 4))
            pygame.draw.rect(surface, dark, (x + w - 14, y + 8, 4, 4))
        elif look.eyes == 1:       # visor
            pygame.draw.rect(surface, dark, (x + 9, y + 9, w - 18, 3),
                             border_radius=1)
        elif look.eyes == 2:       # round eyes
            pygame.draw.circle(surface, dark, (x + 12, y + 10), 2)
            pygame.draw.circle(surface, dark, (x + w - 12, y + 10), 2)
        else:                      # mono-eye
            pygame.draw.circle(surface, dark, (x + w // 2, y + 10), 4)
            pygame.draw.circle(surface, (240, 245, 255),
                               (x + w // 2 - 1, y + 9), 1)

        if look.stripe:
            stripe = tuple(min(255, int(c + (255 - c) * 0.45)) for c in color)
            pygame.draw.rect(surface, stripe, (x + 6, y + 13, w - 12, 2),
                             border_radius=1)

        # Legs, alternating between two frames.
        if look.legs == 0:
            if frame == 0:
                pygame.draw.rect(surface, color, (x, y + h - 7, 7, 6))
                pygame.draw.rect(surface, color, (x + w - 7, y + h - 7, 7, 6))
            else:
                pygame.draw.rect(surface, color, (x + 6, y + h - 7, 7, 7))
                pygame.draw.rect(surface, color, (x + w - 13, y + h - 7, 7, 7))
        elif look.legs == 1:
            step = 0 if frame == 0 else 3
            pygame.draw.rect(surface, color, (x + 8 + step, y + h - 7, 5, 7))
            pygame.draw.rect(surface, color, (x + w - 13 - step, y + h - 7, 5, 7))
        else:
            step = 0 if frame == 0 else 2
            pygame.draw.polygon(surface, color,
                                ((x + 7, y + h - 8), (x + 3 + step, y + h),
                                 (x + 13, y + h - 8)))
            pygame.draw.polygon(surface, color,
                                ((x + w - 7, y + h - 8),
                                 (x + w - 3 - step, y + h),
                                 (x + w - 13, y + h - 8)))

    def draw_ufo(self, surface: pygame.Surface) -> None:
        ufo = self.ufo
        if ufo is None:
            return
        x = int(ufo.x)
        tick = pygame.time.get_ticks()
        y = int(ufo.y) + int(math.sin(tick / 240.0) * 1.5)
        w, h = UFO_W, UFO_H
        cx = x + w // 2

        pygame.draw.ellipse(surface, UFO_COLOR, (x, y + 5, w, h - 5))
        pygame.draw.ellipse(surface, (110, 130, 170), (x, y + 5, w, h - 5), 1)
        pygame.draw.ellipse(surface, (150, 194, 236), (cx - 10, y, 20, 11))
        pygame.draw.ellipse(surface, (78, 118, 168), (cx - 10, y, 20, 11), 1)

        # Running lights blinking in sequence.
        for i in range(4):
            lx = x + 7 + i * (w - 14) // 3
            lit = (tick // 130 + i) % 3 != 0
            pygame.draw.circle(surface, UFO_LIGHT if lit else (96, 70, 52),
                               (lx, y + h - 4), 2)
        if ufo.escort:
            pulse = 0.5 + 0.5 * math.sin(tick / 150.0)
            pygame.draw.ellipse(surface, COMMANDER_COLOR,
                                (x - 2, y + 3, w + 4, h - 1), 1)
            pygame.draw.circle(surface, COMMANDER_COLOR,
                               (cx, y + 1), 2 + int(2 * pulse), 1)

    def draw_boss(self, surface: pygame.Surface) -> None:
        """Draw the active capital ship, its modules and its health bar."""
        boss = self.boss
        if boss is None:
            return
        x, y = int(boss.x), int(boss.y)
        w, h = BOSS_W, BOSS_H
        kind = boss.kind
        flash = self.boss_flash > 0
        enraged = getattr(self, "boss_raged", False)
        if flash:
            hull = dark = rim = light = (255, 255, 255)
            glow_colour = (255, 255, 255)
        elif enraged:
            hull = (255, 96, 118)
            dark = (76, 20, 38)
            rim = (255, 176, 128)
            light = (255, 238, 176)
            glow_colour = (255, 84, 112)
        elif kind == "hive":
            hull, dark, rim, light = HIVE_COLOR, HIVE_DARK, (176, 118, 70), HIVE_LIGHT
            glow_colour = HIVE_SAC_COLOR
        elif kind == "dreadnought":
            hull, dark, rim, light = DREAD_COLOR, DREAD_DARK, (154, 184, 230), DREAD_LIGHT
            glow_colour = DREAD_CORE
        else:
            hull, dark, rim, light = BOSS_COLOR, BOSS_DARK, (170, 110, 150), BOSS_LIGHT
            glow_colour = BOSS_COLOR

        pulse = 0.5 + 0.5 * math.sin(
            pygame.time.get_ticks() / (150.0 if enraged else 330.0))
        glow = pygame.Surface((w + 40, h + 40), pygame.SRCALPHA)
        pygame.draw.ellipse(
            glow, (*glow_colour, int((26 if not enraged else 18) + 18 * pulse)),
            glow.get_rect())
        surface.blit(glow, (x - 20, y - 20))

        if kind == "hive":
            self._draw_hive_hull(surface, x, y, w, h, hull, dark, rim, light)
        elif kind == "dreadnought":
            self._draw_dreadnought_hull(
                surface, x, y, w, h, hull, dark, rim, light)
        else:
            self._draw_sentinel_hull(surface, x, y, w, h, hull, dark, rim, light)
        self.draw_boss_modules(surface, boss, dark, light)
        self.draw_boss_bar(surface, boss, x, y, w, enraged)

    def _draw_sentinel_hull(self, surface: pygame.Surface, x: int, y: int,
                            w: int, h: int, hull, dark, rim, light) -> None:
        # Engine pods either side of the hull.
        pod_y = y + int(h * 0.42)
        pygame.draw.ellipse(surface, dark, (x - 8, pod_y, 32, 24))
        pygame.draw.ellipse(surface, dark, (x + w - 24, pod_y, 32, 24))
        for px in (x + 1, x + w - 27):
            pygame.draw.rect(surface, light, (px, pod_y + 14, 12, 4),
                             border_radius=2)

        # Wide hexagonal hull.
        hull_pts = [
            (x + 12, y + int(h * 0.46)),
            (x + int(w * 0.22), y + int(h * 0.16)),
            (x + int(w * 0.78), y + int(h * 0.16)),
            (x + w - 12, y + int(h * 0.46)),
            (x + int(w * 0.72), y + int(h * 0.88)),
            (x + int(w * 0.28), y + int(h * 0.88)),
        ]
        pygame.draw.polygon(surface, hull, hull_pts)
        pygame.draw.polygon(surface, rim, hull_pts, 2)

        # Cockpit dome with a row of eyes.
        dome = pygame.Rect(x + int(w * 0.26), y + 2, int(w * 0.48),
                           int(h * 0.42))
        pygame.draw.ellipse(surface, dark, dome)
        pygame.draw.arc(surface, rim, dome, math.radians(190),
                        math.radians(350), 2)
        for ex in (-18, 0, 18):
            pygame.draw.circle(surface, light,
                               (x + w // 2 + ex, y + int(h * 0.24)), 4)

        # Vent grille and hull lights.
        for i in range(5):
            vx = x + int(w * 0.34) + i * 12
            pygame.draw.rect(surface, dark, (vx, y + int(h * 0.62), 7, 10),
                             border_radius=2)
        for i in range(4):
            lx = x + int(w * 0.16) + i * int(w * 0.22)
            pygame.draw.circle(surface, light, (lx, y + int(h * 0.44)), 2)

    def _draw_hive_hull(self, surface: pygame.Surface, x: int, y: int,
                        w: int, h: int, hull, dark, rim, light) -> None:
        # Hanging tendrils make the carrier read as organic, not angular.
        for ox, spread in ((0.16, -1), (0.32, -1), (0.68, 1), (0.84, 1)):
            base_x = x + int(w * ox)
            end_x = base_x + spread * 12
            end_y = y + h + 10
            pygame.draw.line(surface, dark, (base_x, y + int(h * 0.72)),
                             (end_x, end_y), 3)
            pygame.draw.circle(surface, rim, (end_x, end_y), 2)

        body = pygame.Rect(x + 4, y + 6, w - 8, h - 8)
        pygame.draw.ellipse(surface, hull, body)
        pygame.draw.ellipse(surface, rim, body, 2)
        for i in range(1, 5):
            yy = y + int(h * (0.22 + 0.12 * i))
            pygame.draw.arc(surface, dark,
                            (x + 14, yy - 8, w - 28, 18),
                            math.radians(200), math.radians(340), 2)
        pygame.draw.ellipse(surface, dark,
                            (x + w // 2 - 18, y + int(h * 0.44), 36, 20))
        pygame.draw.circle(surface, light,
                           (x + w // 2, y + int(h * 0.54)), 5)
        for lx in (x + int(w * 0.18), x + int(w * 0.82)):
            pygame.draw.circle(surface, HIVE_SAC_COLOR,
                               (lx, y + int(h * 0.62)), 2)

    def _draw_dreadnought_hull(self, surface: pygame.Surface, x: int, y: int,
                               w: int, h: int, hull, dark, rim, light) -> None:
        points = [
            (x + 2, y + int(h * 0.55)),
            (x + 18, y + int(h * 0.22)),
            (x + w - 18, y + int(h * 0.22)),
            (x + w - 2, y + int(h * 0.55)),
            (x + w - 18, y + int(h * 0.90)),
            (x + 18, y + int(h * 0.90)),
        ]
        pygame.draw.polygon(surface, hull, points)
        pygame.draw.polygon(surface, rim, points, 2)
        spine = pygame.Rect(x + int(w * 0.30), y + 6,
                            int(w * 0.40), h - 14)
        pygame.draw.rect(surface, dark, spine, border_radius=6)
        pygame.draw.rect(surface, rim, spine, 1, border_radius=6)
        for i in range(3):
            yy = y + 12 + i * 9
            pygame.draw.line(surface, rim, (x + int(w * 0.18), yy),
                             (x + int(w * 0.38), yy), 1)
            pygame.draw.line(surface, rim, (x + int(w * 0.62), yy),
                             (x + int(w * 0.82), yy), 1)
        pygame.draw.circle(surface, DREAD_CORE,
                           (x + w // 2, y + int(h * 0.55)), 9)
        pygame.draw.circle(surface, light,
                           (x + w // 2, y + int(h * 0.55)), 4)
        for i in range(4):
            vx = x + int(w * 0.36) + i * 8
            pygame.draw.rect(surface, light,
                             (vx, y + int(h * 0.72), 4, 6),
                             border_radius=1)

    def draw_boss_modules(self, surface: pygame.Surface, boss,
                          dark, light) -> None:
        """Optional weak points, their damage flash and their mini HP bar."""
        for module in boss.modules:
            rect = module.rect_at(boss)
            colour = BOSS_MODULE_COLORS[module.kind]
            if self.boss_flash > 0 or module.flash > 0:
                colour = (255, 255, 255)
            if not module.alive:
                pygame.draw.rect(surface, (42, 34, 50), rect,
                                 border_radius=4)
                pygame.draw.line(surface, (92, 70, 96),
                                 rect.topleft, rect.bottomright, 1)
                continue
            if module.kind == "gun":
                pygame.draw.rect(surface, dark, rect, border_radius=5)
                pygame.draw.rect(surface, colour, rect, 2, border_radius=5)
                pygame.draw.circle(surface, colour, rect.center, 4)
                pygame.draw.rect(surface, light,
                                 (rect.centerx - 1, rect.bottom - 2, 2, 5))
            elif module.kind == "sac":
                pygame.draw.ellipse(surface, dark, rect)
                pygame.draw.ellipse(surface, colour, rect, 2)
                pygame.draw.circle(surface, colour, rect.center,
                                   max(3, rect.w // 4))
                pygame.draw.circle(surface, light, rect.center, 2)
            else:
                pygame.draw.rect(surface, dark, rect, border_radius=3)
                pygame.draw.rect(surface, colour, rect, 1, border_radius=3)
                pygame.draw.rect(surface, colour,
                                 (rect.centerx - 2, rect.y + 4, 4, rect.h - 4))
                pygame.draw.rect(surface, light,
                                 (rect.centerx - 2, rect.bottom - 4, 4, 4))
            bar = pygame.Rect(rect.x, rect.bottom + 2, rect.w, 2)
            pygame.draw.rect(surface, (26, 18, 36), bar)
            fill_w = max(0, int(bar.w * module.hp / module.max_hp))
            if fill_w:
                pygame.draw.rect(surface, colour,
                                 (bar.x, bar.y, fill_w, bar.h))

    def draw_boss_bar(self, surface: pygame.Surface, boss, x: int, y: int,
                      w: int, enraged: bool) -> None:
        """Segmented hull bar plus the kind, tier and surviving module count."""
        if getattr(self, "boss_entry", 0.0) > 0:
            return
        bar = pygame.Rect(x, y - 14, w, 7)
        pygame.draw.rect(surface, (26, 18, 36), bar, border_radius=3)
        fraction = max(0.0, boss.hp / boss.max_hp)
        ghost = getattr(self, "boss_ghost_hp", boss.hp)
        ghost_fraction = max(fraction, min(1.0, ghost / boss.max_hp))
        if ghost_fraction > fraction:
            ghost_fill = pygame.Rect(
                bar.x + 1, bar.y + 1,
                max(1, int((bar.w - 2) * ghost_fraction)), bar.h - 2)
            pygame.draw.rect(surface, (132, 66, 84), ghost_fill,
                             border_radius=2)
        if fraction > 0:
            colour = ((255, 110, 130) if enraged or fraction < 0.35
                      else (255, 205, 90))
            fill = pygame.Rect(bar.x + 1, bar.y + 1,
                               max(1, int((bar.w - 2) * fraction)), bar.h - 2)
            pygame.draw.rect(surface, colour, fill, border_radius=2)
        for i in range(1, 10):
            tx = bar.x + bar.w * i // 10
            pygame.draw.line(surface, (26, 18, 36), (tx, bar.y + 1),
                             (tx, bar.y + bar.h - 2), 1)
        pygame.draw.rect(surface, (110, 80, 130), bar, width=1,
                         border_radius=3)

        tier = max(1, self.wave // BOSS_EVERY)
        tag = f"{BOSS_LABELS[boss.kind]} {tier}"
        alive = [m for m in boss.modules if m.alive]
        if alive:
            word = (BOSS_MODULE_LABELS[alive[0].kind] if len(alive) == 1
                    else BOSS_MODULE_PLURALS[alive[0].kind])
            tag += f" · {len(alive)} {word}"
        elif boss.modules:
            tag += " · EXPOSED"
        if enraged:
            tag += "  //  OVERDRIVE"
        colour = (255, 150, 168) if enraged else {
            "hive": (255, 210, 150),
            "dreadnought": (205, 225, 255),
        }.get(boss.kind, (255, 196, 214))
        label = self.font_tiny.render(tag, True, colour)
        surface.blit(label, (x + w // 2 - label.get_width() // 2,
                             bar.y - label.get_height() - 3))

    def draw_shields(self, surface: pygame.Surface) -> None:
        if not getattr(self, "shields_active", True):
            return
        for s in self.shields:
            s.draw(surface)

    def draw_drifters(self, surface: pygame.Surface) -> None:
        for d in self.drifters:
            fade = getattr(d, "fade", 1.0)
            if fade < 1.0:
                # Scale the shared tile's global alpha for the blit and put it
                # back afterwards.  Copying the sprite every frame just to
                # adjust one channel was the expensive part.
                stored = d.image.get_alpha()
                d.image.set_alpha(max(0, min(255, round(255 * fade))))
                surface.blit(d.image, (int(d.x), int(d.y)))
                d.image.set_alpha(stored)
            else:
                surface.blit(d.image, (int(d.x), int(d.y)))

    def _bullet_glow(self) -> pygame.Surface:
        """The soft halo behind a player shot, painted once."""
        glow = getattr(self, "_bullet_glow_surface", None)
        if glow is None:
            # Player shots are 4 x 14; sit the halo 4 px outside that box.
            glow = pygame.Surface((12, 22), pygame.SRCALPHA)
            pygame.draw.rect(glow, (*PLAYER_BULLET_COLOR, 60),
                             glow.get_rect(), border_radius=4)
            self._bullet_glow_surface = glow
        return glow

    def draw_bullets(self, surface: pygame.Surface) -> None:
        glow = self._bullet_glow()
        colorblind = bool(getattr(self, "settings", {}).get("colorblind", False))
        player_bullet = (COLORBLIND_PLAYER_BULLET if colorblind
                         else PLAYER_BULLET_COLOR)
        for b in self.player_bullets:
            r = b.rect()
            pygame.draw.rect(surface, player_bullet, r, border_radius=2)
            surface.blit(glow, (r.x - 4, r.y - 4))
        for b in self.alien_bullets:
            r = b.rect()
            if b.kind == "heavy":
                pygame.draw.rect(surface, DREAD_BULLET_COLOR, r,
                                 border_radius=4)
                pygame.draw.rect(surface, (255, 220, 220),
                                 r.inflate(-4, -8), border_radius=2)
                continue
            if b.kind == "hive":
                colour = HIVE_BULLET_COLOR
            elif b.kind == "boss":
                colour = BOSS_BULLET_COLOR
            elif b.kind == "turret":
                colour = TURRET_BULLET_COLOR
            else:
                colour = (COLORBLIND_ALIEN_BULLET if colorblind
                          else ALIEN_BULLET_COLOR)
            pygame.draw.rect(surface, colour, r, border_radius=3)

    def draw_powerup_symbol(self, surface: pygame.Surface, kind: str,
                            rect: pygame.Rect) -> None:
        """Draw a dark vector symbol for a capsule type."""
        dark = (18, 20, 34)
        x, y, w, h = rect
        if kind == "rapid":
            points = (
                (x + w * 0.58, y + h * 0.04),
                (x + w * 0.20, y + h * 0.55),
                (x + w * 0.45, y + h * 0.55),
                (x + w * 0.34, y + h * 0.96),
                (x + w * 0.80, y + h * 0.40),
                (x + w * 0.53, y + h * 0.40),
            )
            pygame.draw.polygon(surface, dark, points)
        elif kind == "triple":
            bullet_w = max(2, w // 7)
            bullet_h = max(5, int(h * 0.58))
            top = y + (h - bullet_h) // 2
            step = max(bullet_w + 1, w // 3)
            for i in (-1, 0, 1):
                bx = x + w // 2 + i * step - bullet_w // 2
                pygame.draw.rect(surface, dark,
                                 (bx, top, bullet_w, bullet_h),
                                 border_radius=1)
                pygame.draw.polygon(surface, dark, (
                    (bx - 1, top + 1),
                    (bx + bullet_w // 2, top - 3),
                    (bx + bullet_w + 1, top + 1),
                ))
        else:
            arm = max(2, w // 5)
            length = max(6, int(w * 0.62))
            cx, cy = x + w // 2, y + h // 2
            half = length // 2
            pygame.draw.rect(surface, dark,
                             (cx - arm // 2, cy - half, arm, length),
                             border_radius=1)
            pygame.draw.rect(surface, dark,
                             (cx - half, cy - arm // 2, length, arm),
                             border_radius=1)

    def _powerup_sprite(self, kind: str,
                        colour: tuple[int, int, int]) -> pygame.Surface:
        """A capsule's body and vector symbol, painted once per kind."""
        key = kind
        cache = self._powerup_sprites
        sprite = cache.get(key)
        if sprite is None:
            sprite = pygame.Surface((POWERUP_SIZE, POWERUP_SIZE),
                                    pygame.SRCALPHA)
            rect = sprite.get_rect()
            pygame.draw.rect(sprite, colour, rect, border_radius=5)
            pygame.draw.rect(sprite, (18, 20, 34), rect, width=2,
                             border_radius=5)
            self.draw_powerup_symbol(sprite, kind, rect.inflate(-6, -6))
            cache[key] = sprite
        return sprite

    def draw_powerups(self, surface: pygame.Surface) -> None:
        tick = pygame.time.get_ticks()
        for powerup in self.powerups:
            colour = POWERUP_COLORS.get(powerup.kind, (255, 255, 255))
            bob = int(math.sin(tick / 170.0 + powerup.x * 0.05) * 1.5)
            rect = pygame.Rect(int(powerup.x), int(powerup.y) + bob,
                               POWERUP_SIZE, POWERUP_SIZE)
            glow = self._powerup_glows.get(colour)
            if glow is None:
                glow = pygame.Surface((rect.w + 12, rect.h + 12),
                                      pygame.SRCALPHA)
                pygame.draw.rect(glow, (*colour, 50), glow.get_rect(),
                                 border_radius=10)
                self._powerup_glows[colour] = glow
            surface.blit(glow, (rect.x - 6, rect.y - 6))
            surface.blit(self._powerup_sprite(powerup.kind, colour),
                         rect.topleft)

    def draw_ship(self, surface: pygame.Surface, x: int, y: int,
                  colour: tuple[int, int, int], lean: int = 0) -> None:
        if getattr(self, "mode", "standard") == "classic":
            sprite = self.arcade_cannon_sprite()
            surface.blit(sprite, (
                x + (PLAYER_W - sprite.get_width()) // 2, y - 6))
            return
        # Twin engine flames flicker behind the hull.
        tick = pygame.time.get_ticks()
        for nx, phase in ((x + 14, 0.0), (x + 31, 1.7)):
            length = 7 + int(4 * (0.5 + 0.5 * math.sin(
                tick / 34.0 + phase + nx * 0.05)))
            pygame.draw.polygon(surface, (255, 132, 54), (
                (nx - 4, y + PLAYER_H - 3), (nx + 4, y + PLAYER_H - 3),
                (nx, y + PLAYER_H + length)))
            pygame.draw.polygon(surface, (255, 232, 170), (
                (nx - 2, y + PLAYER_H - 3), (nx + 2, y + PLAYER_H - 3),
                (nx, y + PLAYER_H + length * 2 // 3)))
        # A small lean makes the ship read as moving without rotating the
        # collision box.
        pygame.draw.rect(surface, colour, (x + 16 + lean, y, 14, 6),
                         border_radius=2)
        pygame.draw.rect(surface, colour, (x + 4 + lean // 2, y + 6,
                                           PLAYER_W - 8, 6))
        pygame.draw.rect(surface, colour, (x, y + 12, PLAYER_W, 6),
                         border_radius=3)
        pygame.draw.rect(surface, (10, 30, 22),
                         (x + 20 + lean, y + 2, 6, 4))

    def draw_muzzle_flash(self, surface: pygame.Surface, x: int, y: int,
                          lean: int = 0) -> None:
        """A brief pale cone above the nose when a shot leaves the ship."""
        mx = x + PLAYER_W // 2 + lean
        pygame.draw.polygon(surface, (255, 244, 190), (
            (mx - 4, y - 1), (mx + 4, y - 1), (mx, y - 13)))
        pygame.draw.circle(surface, (255, 255, 230), (mx, y - 3), 2)

    def draw_dash_shield(self, surface: pygame.Surface, x: int, y: int) -> None:
        """A glowing bubble around the ship during the invulnerable burst."""
        pulse = max(0.0, min(1.0, self.player.dash_time / DASH_TIME))
        w, h = PLAYER_W + 16, PLAYER_H + 18
        shield = pygame.Surface((w + 24, h + 24), pygame.SRCALPHA)
        cx, cy = shield.get_width() // 2, shield.get_height() // 2
        strength = 0.45 + 0.55 * pulse
        for grow, alpha in ((10, 26), (6, 44), (2, 78)):
            pygame.draw.ellipse(
                shield, (140, 240, 255, int(alpha * strength)),
                (cx - w // 2 - grow, cy - h // 2 - grow,
                 w + grow * 2, h + grow * 2))
        pygame.draw.ellipse(shield, (225, 255, 255, int(210 * pulse)),
                            (cx - w // 2, cy - h // 2, w, h), 2)
        surface.blit(shield, (x + PLAYER_W // 2 - cx,
                              y + PLAYER_H // 2 - cy))

    def draw_player(self, surface: pygame.Surface) -> None:
        p = self.player
        x, y = int(p.x), int(p.y)
        if p.dash_time > 0:
            self.draw_dash_shield(surface, x, y)
        if (not getattr(self, "invincible", False)
                and p.invulnerable > 0
                and int(p.invulnerable * 12) % 2 == 0):
            return
        classic = getattr(self, "mode", "standard") == "classic"
        lean = 0 if classic else p.move_dir * (4 if p.dash_time > 0 else 3)
        recoil = (0 if classic
                  else 1 if p.muzzle > MUZZLE_FLASH_TIME * 0.5 else 0)
        ship = self.ship_colour()
        if p.dash_time > 0 and p.dash_dir:
            # Warp trail behind the burst.
            for step, scale in ((1, 0.55), (2, 0.30)):
                ghost = tuple(int(c * scale) for c in ship)
                self.draw_ship(surface, x - p.dash_dir * step * 18, y,
                               ghost, lean)
        self.draw_ship(surface, x, y + recoil, ship, lean)
        if p.muzzle > 0 and not classic:
            self.draw_muzzle_flash(surface, x, y + recoil, lean)
        if getattr(self, "invincible", False):
            self.draw_invincible_glow(surface, x, y + recoil)

    def draw_invincible_glow(self, surface: pygame.Surface, x: int,
                             y: int) -> None:
        """A pulsing red outline around the test-mode ship."""
        pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 170.0)
        box = pygame.Rect(x - 5, y - 5, PLAYER_W + 10, PLAYER_H + 10)
        pygame.draw.rect(surface, (90, 8, 24), box.inflate(4, 4), width=1,
                         border_radius=9)
        pygame.draw.rect(surface, (190, 20, 50), box, width=2,
                         border_radius=8)
        inner = (255, int(70 + 110 * pulse), int(100 + 90 * pulse))
        pygame.draw.rect(surface, inner, box.inflate(-2, -2), width=1,
                         border_radius=7)

    def draw_debris(self, surface: pygame.Surface) -> None:
        if getattr(self, "settings", {}).get("flashes", True):
            for flash in self.flashes:
                fade = max(0.0, min(1.0, flash[2] / flash[3]))
                glow = fade ** 0.6
                colour = (int(flash[4][0] * glow), int(flash[4][1] * glow),
                          int(flash[4][2] * glow))
                radius = int(flash[5] * fade)
                if radius > 0:
                    pygame.draw.circle(surface, colour,
                                       (int(flash[0]), int(flash[1])),
                                       radius)
        for d in self.debris:
            fade = max(0.0, min(1.0, d[4] / d[5]))
            colour = (int(d[6][0] * fade), int(d[6][1] * fade),
                      int(d[6][2] * fade))
            size = int(d[7])
            pygame.draw.rect(surface, colour, (int(d[0]), int(d[1]), size, size))
        for ring in self.rings:
            fade = max(0.0, min(1.0, ring[3] / 0.34))
            colour = (int(ring[4][0] * fade), int(ring[4][1] * fade),
                      int(ring[4][2] * fade))
            pygame.draw.circle(surface, colour,
                               (int(ring[0]), int(ring[1])), int(ring[2]), 2)

    def draw_popups(self, surface: pygame.Surface) -> None:
        """Rising, fading "+points" numbers over where they were earned."""
        for x, y, text, colour, life, total in self.popups:
            fade = max(0.0, min(1.0, life / total))
            label = self.font_tiny.render(text, True, colour)
            # Solid for the first half of its life, then fade away.
            label.set_alpha(int(255 * min(1.0, fade * 2.0)))
            surface.blit(label, (int(x) - label.get_width() // 2, int(y)))

    def draw_hud(self, surface: pygame.Surface) -> None:
        # Live record: follows the running score the moment it passes the board.
        best = max(self.leaderboard.best, self.score)
        best_text = self.text(self.font_hud, f"BEST {best:05d}", UI_RECORD)
        score_text = self.text(self.font_hud, f"SCORE {self.score:05d}",
                               UI_COLOR)

        # A small dark plate sits behind the two live numbers so they stay
        # readable over any cover art.  Their widths are fixed (five digits),
        # so the plate can be built once and reused; the old light rim is gone.
        line_h = self.font_hud.get_height()
        gap = 1
        best_y = 2
        score_y = best_y + line_h + gap
        plate_h = score_y + line_h + 2
        plate_w = max(best_text.get_width(), score_text.get_width()) + 16
        key = (plate_w, plate_h)
        if getattr(self, "_hud_plate_key", None) != key:
            plate = pygame.Surface((plate_w, plate_h), pygame.SRCALPHA)
            pygame.draw.rect(plate, (6, 8, 18, 170),
                             (0, 0, plate_w, plate_h), border_radius=7)
            self._hud_plate = plate
            self._hud_plate_key = key
        surface.blit(self._hud_plate, (LEFT_WALL - 8, 0))

        # A 1px shadow on top of the plate keeps the glyph edges crisp.
        best_shadow = self.text(self.font_hud, f"BEST {best:05d}",
                                (10, 10, 20))
        score_shadow = self.text(self.font_hud, f"SCORE {self.score:05d}",
                                 (10, 10, 20))
        surface.blit(best_shadow, (LEFT_WALL + 1, best_y + 1))
        surface.blit(best_text, (LEFT_WALL, best_y))
        surface.blit(score_shadow, (LEFT_WALL + 1, score_y + 1))
        surface.blit(score_text, (LEFT_WALL, score_y))
        wave = self.text(self.font_small, f"WAVE {self.wave}", UI_DIM)
        surface.blit(wave, (WIDTH // 2 - wave.get_width() // 2, 24))
        script = WAVE_SCRIPT_SHORT.get(
            getattr(self, "wave_script", ""), "")
        mutator = MUTATOR_LABELS.get(
            getattr(self, "wave_mutator", ""), "")
        mode = MODE_LABELS.get(getattr(self, "mode", "standard"), "STANDARD")
        parts = [part for part in (
            mode, script, mutator,
            f"({self.music_genre})" if self.music_genre else "",
        ) if part]
        if parts:
            colour = (255, 214, 120) if mutator else (80, 88, 130)
            label = self.text(self.font_small, " · ".join(parts), colour)
            surface.blit(label, (WIDTH // 2 - label.get_width() // 2, 44))
        if getattr(self, "invincible", False):
            label = self.text(self.font_tiny, "INVINCIBLE", (255, 120, 140))
            surface.blit(label, (RIGHT_WALL - label.get_width(), 4))

        # Fleet progress: the whole formation as a dot map, dimmed where the
        # ranks have been thinned out.  8x4 cells of 4px with a 1px gutter fit
        # under the score without reaching the playfield.
        for a in self.aliens:
            if a.diving and self.boss is not None:
                # Boss summons never join the formation map.
                continue
            cell = 4
            x = LEFT_WALL + a.col * (cell + 1)
            y = 45 + a.row * (cell + 1)
            if not a.alive:
                colour = (40, 44, 68)
            elif a.role == "turret":
                colour = TURRET_BULLET_COLOR
            elif a.role == "shielder":
                colour = SHIELDER_COLOR
            elif a.role == "commander":
                colour = COMMANDER_COLOR
            elif a.role == "bomber":
                colour = BOMBER_COLOR
            else:
                colour = ROW_COLORS[a.row % len(ROW_COLORS)]
            pygame.draw.rect(surface, colour, (x, y, cell, 3))

        # Dash readiness: four chevrons fill back up as the burst recharges.
        # Classic mode has no dash, so it keeps the original HUD clean.
        if getattr(self, "mode", "standard") != "classic":
            if self.player.dash_time > 0:
                charge = 1.0
            elif self.player.dash_cooldown > 0:
                charge = 1.0 - self.player.dash_cooldown / DASH_COOLDOWN
            else:
                charge = 1.0
            filled = int(math.ceil(charge * 4))
            ready = charge >= 1.0
            pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 190.0)
            ship = self.ship_colour()
            for i in range(4):
                x0 = 92 + i * 7
                if i < filled:
                    shade = ship
                    if ready:
                        shade = tuple(int(c * (0.78 + 0.22 * pulse))
                                      for c in ship)
                else:
                    shade = (44, 50, 78)
                pygame.draw.polygon(surface, shade,
                                    ((x0, 48), (x0 + 5, 53), (x0, 58)))

        # Kill chain: how many kills landed inside the chain window.
        if self.combo > 1 and self.combo_time > 0:
            fading = self.combo_time < 0.3
            if fading and int(self.combo_time * 30) % 2:
                chain_colour = (255, 120, 140)
            else:
                chain_colour = (255, 220, 120)
            chain = self.text(
                self.font_tiny,
                f"CHAIN {self.combo}  ×{min(CHAIN_MAX_MULTIPLIER, self.combo)}",
                chain_colour)
            surface.blit(chain, (132, 43))
            track = pygame.Rect(132, 59, chain.get_width(), 3)
            pygame.draw.rect(surface, (42, 38, 54), track)
            fill = pygame.Rect(track.x, track.y,
                               max(1, int(track.w * self.combo_time
                                          / COMBO_WINDOW)), 3)
            pygame.draw.rect(surface, chain_colour, fill)

        # lives as tiny ships, right-aligned
        ship = self.ship_colour()
        for i in range(max(0, self.lives)):
            x = RIGHT_WALL - 26 * (i + 1)
            pygame.draw.rect(surface, ship, (x, 28, 20, 4), border_radius=2)
            pygame.draw.rect(surface, ship, (x + 4, 24, 12, 4), border_radius=2)
        # The slot that was just lost flashes red for a beat.
        if self.hurt_flash > 0 and int(self.hurt_flash * 24) % 2 == 0:
            x = RIGHT_WALL - 26 * (max(0, self.lives) + 1)
            pygame.draw.rect(surface, (255, 80, 105), (x, 28, 20, 4),
                             border_radius=2)
            pygame.draw.rect(surface, (255, 80, 105), (x + 4, 24, 12, 4),
                             border_radius=2)

        # Active boosts as small draining bars, right-aligned under the lives.
        boosts = []
        if self.player.rapid > 0:
            boosts.append(("RAPID", self.player.rapid,
                           POWERUP_RAPID_TIME, (255, 205, 90)))
        if self.player.triple > 0:
            boosts.append(("TRIPLE", self.player.triple,
                           POWERUP_TRIPLE_TIME, (120, 220, 255)))
        if boosts:
            x = RIGHT_WALL
            for name, remaining, duration, colour in reversed(boosts):
                label = self.text(self.font_tiny, name, colour)
                bar_w = 44
                total = label.get_width() + 6 + bar_w
                x -= total
                if remaining < 2.0 and int(remaining * 8) % 2 == 0:
                    colour = (255, 110, 120)
                text = self.text(self.font_tiny, name, colour)
                surface.blit(text, (x, 42))
                track = pygame.Rect(x + label.get_width() + 6, 48, bar_w, 6)
                pygame.draw.rect(surface, (38, 40, 60), track,
                                 border_radius=3)
                fill = pygame.Rect(track.x, track.y,
                                   max(1, int(track.w * min(1.0, remaining
                                       / max(0.001, duration)))), track.h)
                pygame.draw.rect(surface, colour, fill, border_radius=3)
                pygame.draw.rect(surface, (12, 14, 24), track, width=1,
                                 border_radius=3)
                x -= 12

    def draw_leaderboard(self, surface: pygame.Surface) -> None:
        """Scrollable mode-split top-100 tables."""
        title = self.text(self.font_big, "HIGH SCORES", (255, 240, 190))
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 10))

        mode = getattr(self, "scores_board", "standard")
        daily_key = getattr(self, "scores_daily_key", None)
        tabs = (
            ("standard", "STANDARD"),
            ("daily", f"DAILY {daily_key or ''}".rstrip()),
            ("classic", "CLASSIC"),
        )
        gap = 26
        widths = [self.font_small.size(text)[0] for _key, text in tabs]
        total = sum(widths) + gap * (len(tabs) - 1)
        x = (WIDTH - total) // 2
        for (key, text), width in zip(tabs, widths):
            active = key == mode
            colour = (255, 220, 120) if active else UI_DIM
            label = self.text(self.font_small, text, colour)
            surface.blit(label, (x, 58))
            if active:
                pygame.draw.line(surface, (255, 220, 120),
                                 (x, 78), (x + width, 78), 2)
            x += width + gap

        daily = mode == "daily"
        caption_text = (
            "TODAY'S RUNS: STANDARD IN CYAN · CLASSIC IN GREEN · MIXED BY SCORE"
            if daily else
            "BUNKER % = BUNKER CELLS WRECKED BY YOUR OWN BULLETS")
        caption = self.text(self.font_tiny, caption_text, UI_DIM)
        surface.blit(caption, (WIDTH // 2 - caption.get_width() // 2, 84))

        columns = (
            ("RANK", 80),
            ("GRADE", 250),
            ("SCORE", 330),
            ("WAVE", 410),
            ("MODE" if daily else "AVATARS", 560 if daily else 500),
            ("BUNKER", 630),
            ("ACCURACY", 750),
        )
        for label, right in columns:
            text = self.text(self.font_tiny, label, (255, 220, 120))
            if label == "GRADE":
                surface.blit(text, (right - text.get_width() // 2, 104))
            else:
                surface.blit(text, (right - text.get_width(), 104))
        name_head = self.text(self.font_tiny, "NAME", (255, 220, 120))
        surface.blit(name_head, (96, 104))
        pygame.draw.line(surface, (90, 96, 140), (44, 124), (756, 124), 1)

        entries = self.leaderboard.entries_for(mode, daily_key)
        if not entries:
            empty = self.text(self.font_mid, "NO SCORES YET", UI_DIM)
            hint_text = ("Finish a Standard or Classic run today."
                         if daily else "Finish a run to claim a spot.")
            hint = self.text(self.font_small, hint_text, UI_DIM)
            surface.blit(empty, (WIDTH // 2 - empty.get_width() // 2, 260))
            surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, 306))
        else:
            start = self.score_scroll
            visible = entries[start:start + LEADERBOARD_ROWS]
            rank_colors = {1: (255, 225, 120), 2: (220, 225, 240),
                           3: (230, 170, 120)}
            highlight_rank = (self.last_daily_rank if daily
                              else self.last_rank)
            if daily:
                active_board = daily_key == self.last_daily_key
            else:
                active_board = mode == getattr(
                    self, "run_mode", getattr(self, "mode", "standard"))
            for offset, entry in enumerate(visible):
                rank = start + offset + 1
                y = 140 + offset * 25
                highlighted = (active_board
                               and self.score_return_state == "gameover"
                               and rank == highlight_rank)
                if not highlighted and offset % 2:
                    surface.fill((16, 20, 38), (44, y - 2, 712, 22))
                if highlighted:
                    surface.fill((45, 42, 34), (44, y - 2, 712, 22))
                entry_mode = str(entry.get("mode") or "standard")
                if daily:
                    mode_colour = _SCORE_MODE_COLORS.get(
                        entry_mode, UI_COLOR)
                    pygame.draw.rect(surface, mode_colour,
                                     (44, y - 2, 3, 22))
                colour = rank_colors.get(rank, UI_COLOR)
                if highlighted:
                    colour = (255, 230, 140)
                name = str(entry.get("name") or "???")
                name_text = self.text(self.font_small, name, colour)
                surface.blit(name_text, (96, y))
                if highlighted:
                    tag = self.text(self.font_tiny, "NEW", (255, 225, 120))
                    surface.blit(tag, (96 + name_text.get_width() + 7, y + 2))
                grade = str(entry.get("grade") or "")
                if grade in GRADE_COLORS:
                    rating = self.grade_rating(grade, 7)
                    surface.blit(rating, (250 - rating.get_width() // 2,
                                          y + 6))
                else:
                    text = self.text(self.font_small, "—", colour)
                    surface.blit(text, (250 - text.get_width(), y))
                values = [
                    (f"{rank}", 80),
                    (f"{int(entry['score'])}", 330),
                    (f"{int(entry['wave'])}", 410),
                ]
                if daily:
                    mode_text = MODE_LABELS.get(entry_mode, "STANDARD")
                    mode_colour = _SCORE_MODE_COLORS.get(
                        entry_mode, UI_COLOR)
                    text = self.text(self.font_small, mode_text, mode_colour)
                    surface.blit(text, (560 - text.get_width(), y))
                else:
                    values.append((f"{int(entry['avatars'])}", 500))
                values.extend((
                    (f"{entry['bunker']:.1f}%", 630),
                    (f"{entry['accuracy']:.1f}%", 750),
                ))
                for value, right in values:
                    text = self.text(self.font_small, value, colour)
                    surface.blit(text, (right - text.get_width(), y))

            # Scrollbar shows where the visible window sits in the full table.
            if len(entries) > LEADERBOARD_ROWS:
                track = pygame.Rect(772, 140, 4, LEADERBOARD_ROWS * 25 - 4)
                pygame.draw.rect(surface, (38, 42, 70), track, border_radius=2)
                span = LEADERBOARD_ROWS / len(entries)
                thumb_h = max(22, int(track.height * span))
                travel = max(0, track.height - thumb_h)
                offset = (self.score_scroll
                          / max(1, len(entries) - LEADERBOARD_ROWS))
                thumb = pygame.Rect(track.x, track.y + int(travel * offset),
                                    track.w, thumb_h)
                pygame.draw.rect(surface, (150, 170, 230), thumb,
                                 border_radius=2)

            end = start + len(visible)
            footer = self.text(
                self.font_tiny,
                f"SHOWING {start + 1}-{end} OF {len(entries)}", UI_DIM)
            surface.blit(footer, (WIDTH // 2 - footer.get_width() // 2, 536))

        armed = (self.clear_armed
                 and pygame.time.get_ticks() < self.clear_hint_until)
        if armed:
            hint = self.text(
                self.font_tiny,
                f"ERASE ALL {len(entries)} SCORES ON THIS BOARD?  "
                "PRESS DELETE AGAIN",
                (255, 120, 140))
        elif entries:
            hint = self.text(
                self.font_tiny,
                "LEFT/RIGHT BOARD   UP/DOWN SCROLL   L/ESC BACK   "
                "H HELP   F11 FULLSCREEN   DELETE ERASE",
                UI_DIM)
        else:
            hint = self.text(
                self.font_tiny,
                "LEFT/RIGHT BOARD   L/ESC BACK", UI_DIM)
        surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, 566))

    def draw_overlay(self, surface: pygame.Surface) -> None:
        # No story card unless the game-over layer draws one this frame.
        self.story_panel_rect = None
        if self.state == "playing":
            return
        if self.state == "gameover":
            self.draw_gameover_overlay(surface)
            return
        surface.blit(self._shade(SCORES_DIM if self.state == "scores"
                                 else OVERLAY_DIM), (0, 0))

        if self.state == "scores":
            self.draw_leaderboard(surface)
        elif self.state == "title":
            self.draw_title_attract(surface)
            title = self.text(self.font_big, "SPACE INVADERS",
                              (255, 255, 255))
            surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 170))

            mode = MODE_LABELS.get(getattr(self, "mode", "standard"),
                                   "STANDARD")
            mode_line = self.text(
                self.font_tiny,
                f"MODE: {mode}    [1] STANDARD   [2] CLASSIC   "
                f"F2 SETTINGS",
                (255, 220, 120))
            surface.blit(mode_line,
                         (WIDTH // 2 - mode_line.get_width() // 2, 246))

            rows = [
                ("MOVE", "ARROWS  or  A / D"),
                ("FIRE", "SPACE"),
                ("PAUSE", "P"),
                ("HELP", "H  controls / powerups"),
                ("SCORES", "L  leaderboard"),
                ("FULLSCREEN", "F11"),
                ("CRT", "F3 filter   [ / ] intensity"),
                ("MUSIC", "M  mute   ↑/↓ volume   NUMPAD + next"),
                ("QUIT", "ESC"),
            ]
            key_x = WIDTH // 2 - 190
            desc_x = WIDTH // 2 - 30
            for i, (key, desc) in enumerate(rows):
                y = 274 + i * 27
                surface.blit(self.text(self.font_small, key,
                                       (255, 220, 120)), (key_x, y))
                surface.blit(self.text(self.font_small, desc, UI_COLOR),
                             (desc_x, y))

            pulse = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 350)
            start_color = (int(150 + 105 * pulse),) * 3
            start = self.text(
                self.font_mid, "ENTER START   ·   1/2 SELECT MODE",
                start_color)
            # Below the painted cover title, above the floor line.
            surface.blit(start, (WIDTH // 2 - start.get_width() // 2, 524))
        elif self.state == "paused":
            self.draw_pause_screen(surface)
        elif self.state == "help":
            self.draw_help_screen(surface)
        elif self.state == "settings":
            self.draw_settings_screen(surface)

    def _powerup_icon(self, kind: str) -> pygame.Surface:
        """A large capsule illustration for the help card."""
        icons = self._help_icons
        icon = icons.get(kind)
        if icon is None:
            colour = POWERUP_COLORS.get(kind, (255, 255, 255))
            icon = pygame.Surface((66, 66), pygame.SRCALPHA)
            pygame.draw.rect(icon, (*colour, 52), icon.get_rect(),
                             border_radius=18)
            body = pygame.Rect(6, 6, 54, 54)
            pygame.draw.rect(icon, colour, body, border_radius=12)
            pygame.draw.rect(icon, (18, 20, 34), body, width=4,
                             border_radius=12)
            self.draw_powerup_symbol(icon, kind, body.inflate(-18, -18))
            icons[kind] = icon
        return icon

    def draw_help_screen(self, surface: pygame.Surface) -> None:
        """Tabbed field guide: controls, enemies, waves, bosses and scoring."""
        page = getattr(self, "help_page", 0) % len(HELP_PAGES)
        # The guide sits over a frozen fight; cover the top of the playfield so
        # aliens and the HUD do not show through behind the tabs.
        header = getattr(self, "_help_header_band", None)
        if header is None:
            header = pygame.Surface((WIDTH, 112), pygame.SRCALPHA)
            header.fill((7, 9, 22, 236))
            self._help_header_band = header
        surface.blit(header, (0, 0))
        title = self.text(self.font_big, "HELP", (255, 240, 190))
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 4))

        widths = [self.font_tiny.size(f"{i + 1} {name}")[0]
                  for i, name in enumerate(HELP_PAGES)]
        gap = 18
        total = sum(widths) + gap * (len(HELP_PAGES) - 1)
        x = (WIDTH - total) // 2
        for i, (name, width) in enumerate(zip(HELP_PAGES, widths)):
            active = i == page
            colour = (255, 220, 120) if active else UI_DIM
            label = self.text(self.font_tiny, f"{i + 1} {name}", colour)
            surface.blit(label, (x, 68))
            if active:
                pygame.draw.line(surface, (255, 220, 120),
                                 (x, 86), (x + width, 86), 2)
            x += width + gap

        subtitles = (
            "CONTROLS & POWERUPS",
            "ENEMIES & ROAMING HAZARDS",
            "WAVE SCRIPTS & MUTATORS",
            "CAPITAL SHIPS & MODULES",
            "CHAINS, MEDALS, GRADES & MODES",
            "ACHIEVEMENTS & COSMETICS",
            "ACCESSIBILITY & DISPLAY",
        )
        subtitle = self.text(self.font_tiny, subtitles[page], UI_DIM)
        surface.blit(subtitle, (WIDTH // 2 - subtitle.get_width() // 2, 91))

        panel = pygame.Rect(36, 112, 728, 400)
        pygame.draw.rect(surface, (10, 13, 30), panel, border_radius=10)
        pygame.draw.rect(surface, (70, 80, 130), panel, width=1,
                         border_radius=10)

        accent = (255, 220, 120)
        if page == 0:
            self._draw_help_controls(surface, accent)
        elif page == 1:
            self._draw_help_enemies(surface, accent)
        elif page == 2:
            self._draw_help_waves(surface, accent)
        elif page == 3:
            self._draw_help_bosses(surface, accent)
        elif page == 4:
            self._draw_help_scoring(surface, accent)
        elif page == 5:
            self._draw_help_profile(surface, accent)
        else:
            self._draw_help_settings(surface, accent)

        hint = self.text(
            self.font_tiny,
            "LEFT/RIGHT OR 1-7  PAGE      H / ESC  BACK", accent)
        surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, 530))

    def _draw_help_controls(self, surface: pygame.Surface, header) -> None:
        left_head = self.text(self.font_tiny, "CONTROLS", header)
        surface.blit(left_head, (60, 122))
        right_head = self.text(self.font_tiny, "POWERUPS", header)
        surface.blit(right_head, (436, 122))

        rows = (
            ("MOVE", "ARROWS  or  A / D"),
            ("FIRE", "SPACE"),
            ("DASH", "DOUBLE-TAP LEFT / RIGHT"),
            ("PAUSE", "P"),
            ("INVINCIBLE", "I  (TESTING)"),
            ("HELP", "H  GUIDE   /   F2  SETTINGS"),
            ("SCORES", "L  /  LEFT-RIGHT BOARDS"),
            ("SCROLL", "UP / DOWN  OR  WHEEL"),
            ("ERASE", "DELETE ON SCORES (TWICE)"),
            ("MUSIC", "M  MUTE / UNMUTE"),
            ("VOLUME", "UP / DOWN  10% STEPS"),
            ("NEXT SONG", "NUMPAD +"),
            ("CRT FILTER", "F3   [ / ]  INTENSITY"),
            ("FULLSCREEN", "F11  or  ALT+ENTER"),
            ("NASA STORY", "←/→ PREV/NEXT  C COPY RESULT"),
            ("MODES", "1 STANDARD  2 CLASSIC"),
            ("START", "ENTER"),
            ("QUIT", "ESC  (OR LEAVE FULLSCREEN)"),
        )
        key_x, desc_x = 60, 166
        for i, (key, desc) in enumerate(rows):
            y = 146 + i * 19
            surface.blit(self.text(self.font_tiny, key, header), (key_x, y))
            surface.blit(self.text(self.font_tiny, desc, UI_COLOR),
                         (desc_x, y))

        powerup_notes = {
            "rapid": ("FASTER FIRE",
                      f"FOR {POWERUP_RAPID_TIME:.0f} SECONDS",
                      "HOLD FIRE TO SPRAY"),
            "triple": ("THREE-WAY SHOT",
                       f"FOR {POWERUP_TRIPLE_TIME:.0f} SECONDS",
                       "ONE PRESS, THREE BULLETS"),
            "repair": ("REBUILDS BUNKERS", "INSTANTLY",
                       "RESTORES EVERY BUNKER"),
        }
        icon_x, text_x = 438, 516
        for i, kind in enumerate(POWERUP_KINDS):
            y = 146 + i * 96
            name, detail, extra = powerup_notes[kind]
            surface.blit(self._powerup_icon(kind), (icon_x, y))
            colour = POWERUP_COLORS.get(kind, (255, 255, 255))
            surface.blit(self.text(self.font_small, name, colour),
                         (text_x, y + 5))
            surface.blit(self.text(self.font_tiny, detail, UI_DIM),
                         (text_x, y + 29))
            surface.blit(self.text(self.font_tiny, extra, UI_DIM),
                         (text_x, y + 47))

        note = self.text(
            self.font_tiny,
            "POWERUPS DROP FROM SOME DESTROYED INVADERS. "
            "FLY INTO OR SHOOT A CAPSULE TO COLLECT IT.", UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 492))

    def enemy_help_icon(self, role: str) -> pygame.Surface:
        """A cached mini portrait using the game's actual enemy art."""
        cache = getattr(self, "_help_enemy_icons", None)
        if cache is None:
            cache = {}
            self._help_enemy_icons = cache
        icon = cache.get(role)
        if icon is not None:
            return icon
        if role == "roamer":
            icon = pygame.Surface((ALIEN_W + 12, ALIEN_H + 22),
                                  pygame.SRCALPHA)
            for i, (dx, dy, radius) in enumerate(
                    ((-16, 8, 2), (-13, 12, 2), (-10, 15, 3))):
                pygame.draw.circle(
                    icon, (255, 140, 220, 70 + i * 55),
                    (icon.get_width() // 2 + dx,
                     icon.get_height() // 2 + dy), radius)
            if self.avatar_tiles:
                badge = pygame.transform.smoothscale(
                    self.avatar_tiles[0][0], (34, 34))
                icon.blit(badge, (6, 6))
            else:
                cx = cy = 23
                pygame.draw.circle(icon, (58, 36, 72), (cx, cy), 17)
                pygame.draw.circle(icon, (255, 140, 220), (cx, cy), 17, 2)
                pygame.draw.polygon(
                    icon, (255, 235, 255), self._star_points(cx, cy, 10))
            pygame.draw.lines(icon, (255, 140, 220), False,
                              ((2, 19), (6, 23), (2, 27)), 2)
            pygame.draw.lines(icon, (255, 140, 220), False,
                              ((44, 19), (40, 23), (44, 27)), 2)
            cache[role] = icon
            return icon
        row = {"grunt": 0, "turret": 0, "shielder": 3,
               "commander": 0, "bomber": 2}.get(role, 0)
        colour = ROW_COLORS[row % len(ROW_COLORS)]
        icon = pygame.Surface((ALIEN_W + 12, ALIEN_H + 22),
                              pygame.SRCALPHA)
        x, y = 6, 12
        dummy = Alien(col=0, row=row, x=0, y=0, role=role,
                      drop_timer=1.0)
        self.draw_alien_sprite(icon, x, y, colour, 0, alien_look(1))
        if role == "shielder":
            self.draw_shielder_plate(icon, x, y)
        elif role == "turret":
            self.draw_turret_marker(icon, dummy, x, y)
        elif role == "commander":
            self.draw_commander_marker(icon, x, y)
        elif role == "bomber":
            self.draw_bomber_marker(icon, dummy, x, y)
        cache[role] = icon
        return icon

    def wave_help_icon(self, kind: str) -> pygame.Surface:
        """A cached 48x40 motif for a wave script or mutator."""
        cache = getattr(self, "_help_wave_icons", None)
        if cache is None:
            cache = {}
            self._help_wave_icons = cache
        icon = cache.get(kind)
        if icon is not None:
            return icon
        icon = pygame.Surface((48, 40), pygame.SRCALPHA)
        if kind == "pincer":
            for row in range(3):
                for col in range(3):
                    y = 8 + row * 8
                    pygame.draw.rect(icon, ROW_COLORS[1],
                                     (4 + col * 7, y, 5, 4))
                    pygame.draw.rect(icon, ROW_COLORS[2],
                                     (28 + col * 7, y, 5, 4))
        elif kind == "turret":
            for x in (6, 20, 34):
                pygame.draw.rect(icon, TURRET_BULLET_COLOR,
                                 (x, 10, 10, 10), 2, border_radius=3)
                pygame.draw.circle(icon, TURRET_CORE_COLOR,
                                   (x + 5, 15), 2)
        elif kind == "siege":
            pygame.draw.rect(icon, (65, 190, 130),
                             (5, 24, 38, 12), border_radius=5)
            pygame.draw.rect(icon, (10, 30, 22), (16, 30, 16, 6),
                             border_radius=3)
            for x in (8, 20, 32):
                pygame.draw.rect(icon, ALIEN_BULLET_COLOR,
                                 (x, 4, 4, 11), border_radius=2)
        elif kind == "frenzy":
            for y in (8, 17, 26):
                pygame.draw.lines(icon, (255, 110, 90), False,
                                  ((8, y), (24, y + 6), (40, y)), 3)
        elif kind == "overcharge":
            bolt = ((25, 3), (10, 22), (21, 22), (15, 37),
                    (39, 15), (27, 15))
            pygame.draw.polygon(icon, (255, 225, 100), bolt)
            pygame.draw.polygon(icon, (30, 24, 40), bolt, 1)
        elif kind == "convoy":
            pygame.draw.ellipse(icon, UFO_COLOR, (6, 9, 36, 10))
            pygame.draw.ellipse(icon, (150, 194, 236), (17, 4, 14, 8))
            pygame.draw.ellipse(icon, (255, 214, 120),
                                (4, 8, 40, 12), 1)
            pygame.draw.rect(icon, (150, 255, 195),
                             (20, 27, 8, 9), border_radius=3)
        cache[kind] = icon
        return icon

    def boss_help_icon(self, kind: str) -> pygame.Surface:
        """A cached mini capital-ship portrait with its module markers."""
        cache = getattr(self, "_help_boss_icons", None)
        if cache is None:
            cache = {}
            self._help_boss_icons = cache
        icon = cache.get(kind)
        if icon is not None:
            return icon
        art = pygame.Surface((BOSS_W + 24, BOSS_H + 20), pygame.SRCALPHA)
        x, y = 12, 6
        if kind == "hive":
            self._draw_hive_hull(art, x, y, BOSS_W, BOSS_H,
                                 HIVE_COLOR, HIVE_DARK,
                                 (176, 118, 70), HIVE_LIGHT)
        elif kind == "dreadnought":
            self._draw_dreadnought_hull(art, x, y, BOSS_W, BOSS_H,
                                        DREAD_COLOR, DREAD_DARK,
                                        (154, 184, 230), DREAD_LIGHT)
        else:
            self._draw_sentinel_hull(art, x, y, BOSS_W, BOSS_H,
                                     BOSS_COLOR, BOSS_DARK,
                                     (170, 110, 150), BOSS_LIGHT)
        for module_kind, ox, oy, w, h in BOSS_MODULE_LAYOUTS.get(kind, ()):
            pygame.draw.rect(art, BOSS_MODULE_COLORS[module_kind],
                             (x + ox, y + oy, w, h), 2, border_radius=3)
            pygame.draw.circle(art, (255, 255, 255),
                               (x + ox + w // 2, y + oy + h // 2), 2)
        icon = pygame.transform.smoothscale(art, (100, int(
            100 * art.get_height() / art.get_width())))
        cache[kind] = icon
        return icon

    def scoring_help_icon(self, key: str) -> pygame.Surface:
        """A cached motif for a scoring or mode concept."""
        cache = getattr(self, "_help_scoring_icons", None)
        if cache is None:
            cache = {}
            self._help_scoring_icons = cache
        icon = cache.get(key)
        if icon is not None:
            return icon
        icon = pygame.Surface((30, 30), pygame.SRCALPHA)
        if key == "chain":
            pygame.draw.circle(icon, (255, 214, 120), (11, 15), 7, 2)
            pygame.draw.circle(icon, (255, 214, 120), (19, 15), 7, 2)
        elif key == "break":
            pygame.draw.arc(icon, (255, 110, 120),
                            (6, 6, 18, 18), 0.4, 2.8, 2)
            pygame.draw.arc(icon, (255, 110, 120),
                            (6, 6, 18, 18), 3.5, 5.9, 2)
        elif key in ("gold", "silver", "bronze"):
            colour = {"gold": (255, 225, 120),
                      "silver": (220, 225, 240),
                      "bronze": (230, 170, 120)}[key]
            pygame.draw.polygon(icon, colour,
                                self._star_points(15, 15, 11))
        elif key == "grade":
            for i in range(5):
                pygame.draw.polygon(
                    icon, (255, 225, 120),
                    self._star_points(3 + i * 6, 15, 3))
        elif key == "standard":
            for i, colour in enumerate(ROW_COLORS):
                pygame.draw.rect(icon, colour,
                                 (3 + i * 6, 12, 5, 5))
            pygame.draw.circle(icon, (255, 225, 120), (15, 7), 3)
        elif key == "daily":
            pygame.draw.rect(icon, (210, 230, 255),
                             (5, 5, 20, 20), 1, border_radius=3)
            pygame.draw.line(icon, (210, 230, 255), (5, 11), (25, 11), 1)
            pygame.draw.rect(icon, (255, 214, 120), (15, 14, 6, 6))
        elif key == "classic":
            small = pygame.transform.smoothscale(
                self.enemy_help_icon("grunt"), (26, 26))
            icon.blit(small, (2, 2))
        cache[key] = icon
        return icon

    def _draw_help_enemies(self, surface: pygame.Surface, header) -> None:
        rows = (
            ((255, 105, 180), "GRUNT",
             "row-coloured invader; marches and fires straight down"),
            ((255, 176, 92), "TURRET",
             "orange brackets; locks on, then fires an aimed bolt; +10"),
            ((140, 235, 255), "SHIELDER",
             "cyan plate absorbs one hit; the second hit kills; +15"),
            ((255, 214, 120), "COMMANDER",
             "gold crown; faster ordinary fire and bolts while alive; +25"),
            ((255, 132, 104), "BOMBER",
             "red bomb bays; drops slow mines that crack bunkers; +20"),
            ((255, 140, 220), "ROAMER",
             "bouncing avatar badge; fades out if ignored; +10–100"),
        )
        surface.blit(self.text(self.font_tiny, "ENEMY", header),
                     (60, 122))
        surface.blit(self.text(self.font_tiny, "TELL / EFFECT / POINTS",
                               header), (250, 122))
        for i, (colour, _name, description) in enumerate(rows):
            y = 152 + i * 48
            role = ("grunt", "turret", "shielder",
                    "commander", "bomber", "roamer")[i]
            surface.blit(self.enemy_help_icon(role), (60, y - 12))
            surface.blit(self.text(self.font_small, _name, colour),
                         (114, y - 2))
            surface.blit(self.text(self.font_tiny, description, UI_COLOR),
                         (250, y))
        note = self.text(
            self.font_tiny,
            "TURRET RETICLES LOCK WHERE THE SHIP WAS. "
            "MOVE AFTER THE LOCK TO DODGE.", UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 442))
        note2 = self.text(
            self.font_tiny,
            "SHIELDERS AND TURRETS COUNT AS HITS BUT ONLY KILLS BUILD CHAINS.",
            UI_DIM)
        surface.blit(note2, (WIDTH // 2 - note2.get_width() // 2, 466))

    def _draw_help_waves(self, surface: pygame.Surface, header) -> None:
        rows = (
            ((255, 220, 120), "PINCER",
             "54 px central corridor; shielders guard the inner corners"),
            ((255, 176, 92), "TURRET NEST",
             "three back-row turrets; aimed bolts with a lock telegraph"),
            ((255, 104, 88), "BUNKER SIEGE",
             "classic cast; ordinary fire interval ×0.65"),
            ((255, 214, 120), "FRENZY",
             "from wave 9; dive intervals ×0.70"),
            ((255, 214, 120), "OVERCHARGE",
             "from wave 9; fire interval ×0.85; kills pay ×1.25"),
            ((255, 214, 120), "CONVOY",
             "from wave 9; escort saucer always drops a capsule"),
        )
        surface.blit(self.text(self.font_tiny, "SCRIPT / MUTATOR", header),
                     (60, 122))
        surface.blit(self.text(self.font_tiny, "WHAT CHANGES", header),
                     (230, 122))
        for i, (colour, name, description) in enumerate(rows):
            y = 152 + i * 42
            kind = ("pincer", "turret", "siege",
                    "frenzy", "overcharge", "convoy")[i]
            surface.blit(self.wave_help_icon(kind), (60, y - 10))
            surface.blit(self.text(self.font_tiny, name, colour), (114, y))
            surface.blit(self.text(self.font_tiny, description, UI_COLOR),
                         (230, y))
        note = self.text(
            self.font_tiny,
            "BOSS WAVES SKIP SCRIPTS AND MUTATORS; THE ROTATION RESUMES AFTER.",
            UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 442))
        note2 = self.text(
            self.font_tiny,
            "THE NEXT WAVE CARD NAMES THE SCRIPT AND ANY MUTATOR.",
            UI_DIM)
        surface.blit(note2, (WIDTH // 2 - note2.get_width() // 2, 468))

    def _draw_help_bosses(self, surface: pygame.Surface, header) -> None:
        rows = (
            ((238, 120, 190), "SENTINEL", "2 GUN PODS",
             "fan, aimed spread and rain; dead pods remove shots"),
            ((220, 150, 80), "HIVE", "3 SPAWN SACS",
             "brood bursts, spore rain, aimed pair; sacs feed kamikazes"),
            ((120, 160, 220), "DREADNOUGHT", "2 RAIL CANNONS",
             "broadside, heavy rails, 9-lane wall with one safe lane"),
        )
        surface.blit(self.text(self.font_tiny, "CAPITAL SHIP", header),
                     (60, 122))
        surface.blit(self.text(self.font_tiny, "MODULES", header),
                     (340, 122))
        surface.blit(self.text(self.font_tiny, "SIGNATURE ATTACKS", header),
                     (430, 122))
        for i, (colour, name, modules, description) in enumerate(rows):
            y = 152 + i * 76
            kind = ("sentinel", "hive", "dreadnought")[i]
            surface.blit(self.boss_help_icon(kind), (60, y - 18))
            surface.blit(self.text(self.font_small, name, colour),
                         (170, y - 6))
            surface.blit(self.text(self.font_tiny, modules, UI_COLOR),
                         (340, y - 6))
            surface.blit(self.text(self.font_tiny, description, UI_DIM),
                         (170, y + 20))
        note = self.text(
            self.font_tiny,
            "MODULES ABSORB SHOTS FIRST, HAVE THEIR OWN HP BARS, PAY BONUS",
            UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 420))
        note2 = self.text(
            self.font_tiny,
            "POINTS AND REMOVE ATTACKS. THE HULL IS VULNERABLE ELSEWHERE.",
            UI_DIM)
        surface.blit(note2, (WIDTH // 2 - note2.get_width() // 2, 446))
        note3 = self.text(
            self.font_tiny,
            "EVERY FIFTH WAVE: SENTINEL -> HIVE -> DREADNOUGHT.",
            (255, 220, 120))
        surface.blit(note3, (WIDTH // 2 - note3.get_width() // 2, 478))

    def _draw_help_scoring(self, surface: pygame.Surface, header) -> None:
        lines = (
            ("CHAIN", "kills within 1.35 s multiply points, capped at ×8"),
            ("BREAK", "taking a hit or clearing a wave resets the chain"),
            ("GOLD", "no lives lost and no bunker cells lost; +500"),
            ("SILVER", "no lives lost and ≤15% bunker loss; +250"),
            ("BRONZE", "no lives lost; +100"),
            ("GRADE", "five-star rating from score, accuracy, bunker, chains, medals"),
            ("STANDARD", "every current system; separate board"),
            ("DAILY", "today's Standard and Classic runs, mixed; a board, not a mode"),
            ("CLASSIC", "original arcade grunts, bunkers and cannon; no extras"),
        )
        for i, (key, description) in enumerate(lines):
            y = 128 + i * 34
            surface.blit(self.scoring_help_icon(key.lower()), (60, y - 3))
            surface.blit(self.text(self.font_tiny, key, header), (100, y))
            surface.blit(self.text(self.font_tiny, description, UI_COLOR),
                         (210, y))
        note = self.text(
            self.font_tiny,
            "BOSS PAYOUTS ARE FIXED; MODULE BONUSES DO NOT BUILD CHAINS.",
            UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 452))
        note2 = self.text(
            self.font_tiny,
            "THE LEADERBOARD OPENS ON YOUR MODE'S BOARD AND SWITCHES WITH ←/→.",
            UI_DIM)
        surface.blit(note2, (WIDTH // 2 - note2.get_width() // 2, 478))

    def _draw_help_profile(self, surface: pygame.Surface, header) -> None:
        profile = getattr(self, "profile", {}) or {}
        runs = int(profile.get("runs", 0))
        best = int(profile.get("best_score", 0))
        wave = int(profile.get("best_wave", 0))
        bosses = int(profile.get("bosses_killed", 0))
        modules = int(profile.get("modules_destroyed", 0))
        gold = int(profile.get("gold_medals", 0))
        silver = int(profile.get("silver_medals", 0))
        bronze = int(profile.get("bronze_medals", 0))
        stats = self.text(
            self.font_tiny,
            f"RUNS {runs}    BEST {best}    WAVE {wave}    "
            f"BOSSES {bosses}    MODULES {modules}", UI_COLOR)
        surface.blit(stats, (60, 124))
        streak = int(profile.get("daily_streak", 0))
        medals = self.text(
            self.font_tiny,
            f"MEDALS  G {gold}   S {silver}   B {bronze}    "
            f"DAILY STREAK {streak}",
            (255, 220, 120))
        surface.blit(medals, (60, 146))

        surface.blit(self.text(self.font_tiny, "ACHIEVEMENTS", header),
                     (60, 180))
        earned = set(profile.get("achievements", []))
        half = (len(ACHIEVEMENTS) + 1) // 2
        for i, (achievement_id, label, description, _predicate) in enumerate(
                ACHIEVEMENTS):
            column = 0 if i < half else 1
            row = i if column == 0 else i - half
            x = 60 if column == 0 else 410
            y = 210 + row * 32
            done = achievement_id in earned
            colour = (150, 255, 195) if done else UI_DIM
            pygame.draw.rect(surface, (28, 34, 50), (x, y, 11, 11),
                             border_radius=2)
            if done:
                pygame.draw.line(surface, colour, (x + 2, y + 6),
                                 (x + 5, y + 9), 2)
                pygame.draw.line(surface, colour, (x + 5, y + 9),
                                 (x + 10, y + 2), 2)
            surface.blit(self.text(self.font_tiny, label, colour),
                         (x + 18, y - 2))
            surface.blit(self.text(self.font_tiny, description, UI_DIM),
                         (x + 18, y + 12))

        surface.blit(self.text(self.font_tiny, "SHIP PALETTES", header),
                     (60, 386))
        unlocked = set(profile.get("unlocked_palettes", ["classic"]))
        for i, palette in enumerate(SHIP_PALETTES):
            x = 60 + i * 150
            label = SHIP_PALETTE_LABELS[palette]
            colour = SHIP_PALETTES[palette]
            available = palette in unlocked
            swatch = colour if available else (50, 54, 70)
            pygame.draw.rect(surface, swatch, (x, 410, 14, 14),
                             border_radius=3)
            text_colour = (255, 230, 140) if available else UI_DIM
            surface.blit(self.text(self.font_tiny, label, text_colour),
                         (x + 22, 408))
        note = self.text(
            self.font_tiny,
            "ICE: 5 GOLD MEDALS    SOLAR: S RANK    VIOLET: 3 CAPITALS",
            UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 446))
        note2 = self.text(
            self.font_tiny,
            "SELECT AN UNLOCKED PALETTE IN F2 SETTINGS. COSMETIC ONLY.",
            (255, 220, 120))
        surface.blit(note2, (WIDTH // 2 - note2.get_width() // 2, 472))

    def _draw_help_settings(self, surface: pygame.Surface, header) -> None:
        surface.blit(self.text(self.font_tiny, "COLORBLIND BULLETS", header),
                     (60, 122))
        intro = self.text(
            self.font_tiny,
            "SWAP THE ORDINARY BULLET PALETTE FOR A HIGH-CONTRAST PAIR.",
            UI_COLOR)
        surface.blit(intro, (60, 146))
        intro2 = self.text(
            self.font_tiny,
            "TOGGLE IN F2 → COLORBLIND BULLETS. SPECIAL BULLETS KEEP "
            "THEIR OWN COLORS.", UI_DIM)
        surface.blit(intro2, (60, 166))

        panels = (
            (pygame.Rect(60, 194, 330, 190), "COLORBLIND OFF",
             PLAYER_BULLET_COLOR, ALIEN_BULLET_COLOR, UI_DIM),
            (pygame.Rect(410, 194, 330, 190), "COLORBLIND ON",
             COLORBLIND_PLAYER_BULLET, COLORBLIND_ALIEN_BULLET,
             (255, 220, 120)),
        )
        for panel, title, player_bullet, enemy_bullet, title_colour in panels:
            pygame.draw.rect(surface, (14, 18, 36), panel, border_radius=8)
            pygame.draw.rect(surface, (62, 72, 112), panel, 1,
                             border_radius=8)
            label = self.text(self.font_small, title, title_colour)
            surface.blit(label, (panel.centerx - label.get_width() // 2,
                                 panel.y + 10))
            for x, colour, name in (
                (panel.x + 20, player_bullet, "PLAYER"),
                (panel.x + 188, enemy_bullet, "ENEMY"),
            ):
                pygame.draw.rect(surface, colour, (x, panel.y + 38, 8, 8),
                                 border_radius=2)
                surface.blit(self.text(self.font_tiny, name, UI_COLOR),
                             (x + 13, panel.y + 35))
            # Enemy fire.
            for i in range(3):
                r = pygame.Rect(panel.centerx - 58, panel.y + 62 + i * 23,
                                6, 16)
                pygame.draw.rect(surface, enemy_bullet, r, border_radius=3)
            # Player shot and ship.
            shot = pygame.Rect(panel.centerx + 54, panel.y + 68, 4, 14)
            pygame.draw.rect(surface, player_bullet, shot, border_radius=2)
            self.draw_ship(surface, panel.centerx - 23,
                           panel.bottom - 44, self.ship_colour())

        note = self.text(
            self.font_tiny,
            "TURRET, HIVE, BOSS AND HEAVY SHOTS KEEP THEIR DISTINCT "
            "COLORS AND SHAPES.", UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 404))
        note2 = self.text(
            self.font_tiny,
            "COLORBLIND BULLETS IS COSMETIC ONLY; HITBOXES AND DAMAGE "
            "DO NOT CHANGE.", UI_DIM)
        surface.blit(note2, (WIDTH // 2 - note2.get_width() // 2, 430))

    def draw_settings_screen(self, surface: pygame.Surface) -> None:
        """Accessibility and display options, persisted by main."""
        band = getattr(self, "_settings_header_band", None)
        if band is None:
            band = pygame.Surface((WIDTH, 140), pygame.SRCALPHA)
            band.fill((7, 9, 22, 236))
            self._settings_header_band = band
        surface.blit(band, (0, 0))
        title = self.text(self.font_big, "SETTINGS", (255, 240, 190))
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 48))
        subtitle = self.text(self.font_small,
                             "ACCESSIBILITY & DISPLAY", UI_DIM)
        surface.blit(subtitle, (WIDTH // 2 - subtitle.get_width() // 2, 116))

        panel = pygame.Rect(120, 140, 560, 330)
        pygame.draw.rect(surface, (10, 13, 30), panel, border_radius=10)
        pygame.draw.rect(surface, (70, 80, 130), panel, width=1,
                         border_radius=10)
        header = (255, 220, 120)
        surface.blit(self.text(self.font_tiny, "SETTING", header), (160, 158))
        value_head = self.text(self.font_tiny, "VALUE", header)
        surface.blit(value_head, (640 - value_head.get_width(), 158))
        pygame.draw.line(surface, (48, 56, 96), (152, 178), (648, 178), 1)

        values = {
            "shake": f"{round(float(self.settings.get('shake', 1.0)) * 100)}%",
            "flashes": "ON" if self.settings.get("flashes", True) else "OFF",
            "colorblind": ("ON" if self.settings.get("colorblind", False)
                           else "OFF"),
            "palette": SHIP_PALETTE_LABELS.get(
                str(self.settings.get("palette", "classic")), "CLASSIC"),
            "crt_preset": str(self.settings.get("crt_preset", "medium")).upper(),
            "crt_intensity": (
                f"{round(float(self.settings.get('crt_intensity', 1.0)) * 100)}%"),
            "back": "RETURN",
        }
        for i, key in enumerate(SETTINGS_ITEMS):
            y = 192 + i * 40
            selected = i == getattr(self, "settings_index", 0)
            if selected:
                pygame.draw.rect(surface, (38, 36, 52),
                                 (136, y - 6, 528, 30), border_radius=4)
            label_colour = (255, 230, 140) if selected else UI_COLOR
            label = self.text(self.font_small, SETTINGS_LABELS[key],
                              label_colour)
            surface.blit(label, (160, y))
            value = values[key]
            if value in ("ON", "OFF"):
                colour = (150, 255, 195) if value == "ON" else (255, 120, 140)
            else:
                colour = (255, 230, 140) if selected else UI_COLOR
            value_label = self.text(self.font_small, value, colour)
            surface.blit(value_label, (640 - value_label.get_width(), y))
            if key in ("flashes", "colorblind"):
                bar_colour = ((150, 255, 195) if value == "ON"
                              else (90, 54, 72))
                pygame.draw.rect(surface, bar_colour, (150 - 26, y + 2, 14, 14),
                                 border_radius=4)
                if value == "ON":
                    pygame.draw.line(surface, (10, 26, 18),
                                     (154, y + 9), (158, y + 13), 2)
                    pygame.draw.line(surface, (10, 26, 18),
                                     (158, y + 13), (164, y + 4), 2)

        mode = MODE_LABELS.get(getattr(self, "mode", "standard"), "STANDARD")
        mode_colour = (CLASSIC_GREEN if getattr(self, "mode", "") == "classic"
                       else (140, 220, 255))
        mode_line = self.text(self.font_small, f"MODE: {mode}", mode_colour)
        surface.blit(mode_line,
                     (WIDTH // 2 - mode_line.get_width() // 2, 484))
        mode_hint = self.text(
            self.font_tiny,
            "1  STANDARD     2  CLASSIC     ·     SWITCH + START NEW RUN",
            (255, 220, 120))
        surface.blit(mode_hint,
                     (WIDTH // 2 - mode_hint.get_width() // 2, 508))
        note = self.text(
            self.font_tiny,
            "PALETTES UNLOCK VIA GOLD MEDALS, S RANKS AND CAPITAL KILLS.",
            UI_DIM)
        surface.blit(note, (WIDTH // 2 - note.get_width() // 2, 532))
        hint = self.text(
            self.font_tiny,
            "UP/DOWN SELECT   LEFT/RIGHT CHANGE   ENTER TOGGLE   "
            "ESC / F2 BACK", UI_DIM)
        surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, 556))

    def draw_title_attract(self, surface: pygame.Surface) -> None:
        """A quiet marching fleet and the occasional saucer behind the title."""
        tick = pygame.time.get_ticks() / 1000.0
        spacing = 39
        width = COLS * ALIEN_W + (COLS - 1) * (spacing - ALIEN_W)
        margin = LEFT_WALL + 16
        travel = max(0, WIDTH - margin * 2 - width)
        base = margin + (0.5 + 0.5 * math.sin(tick * 0.34)) * travel
        frame = int(tick * 3.2) % 2
        look = alien_look(1)
        classic = getattr(self, "mode", "standard") == "classic"
        for i in range(COLS):
            x = int(base + i * spacing)
            y = int(104 + math.sin(tick * 2.1 + i * 0.55) * 2)
            if classic:
                sprite = self.classic_invader_sprite(i % ROWS, frame)
                surface.blit(sprite, (
                    x + (ALIEN_W - sprite.get_width()) // 2, y))
                continue
            colour = tuple(int(c * 0.58) for c in ROW_COLORS[i % len(ROW_COLORS)])
            self.draw_alien_sprite(surface, x, y, colour, frame, look)

        cycle = tick % 13.0
        if cycle < 3.0:
            progress = cycle / 3.0
            x = int(-40 + progress * (WIDTH + 80))
            y = 74 + int(math.sin(tick * 3.0) * 2)
            pygame.draw.ellipse(surface, (92, 104, 138), (x, y + 3, 32, 9))
            pygame.draw.ellipse(surface, (142, 160, 196), (x + 8, y, 16, 7))
            pygame.draw.circle(surface, (255, 118, 76), (x + 16, y + 9), 2)

    def draw_pause_screen(self, surface: pygame.Surface) -> None:
        """Pause doubles as a run summary and a quiet controls reminder."""
        title = self.text(self.font_big, "PAUSED", UI_COLOR)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 108))
        resume = self.text(self.font_small, "press P to resume", UI_DIM)
        surface.blit(resume, (WIDTH // 2 - resume.get_width() // 2, 174))

        panel = pygame.Rect(96, 210, 608, 272)
        pygame.draw.rect(surface, (10, 13, 30), panel, border_radius=10)
        pygame.draw.rect(surface, (70, 80, 130), panel, width=1,
                         border_radius=10)
        stats = self.run_stats()
        line = self.text(
            self.font_mid,
            f"SCORE {self.score:05d}    WAVE {self.wave}    LIVES {self.lives}",
            UI_COLOR)
        surface.blit(line, (WIDTH // 2 - line.get_width() // 2, 230))
        mode = MODE_LABELS.get(getattr(self, "mode", "standard"), "STANDARD")
        detail = self.text(
            self.font_small,
            f"ACCURACY {stats['accuracy']:.1f}%    "
            f"BUNKERS SHOT {stats['bunker']:.1f}%    "
            f"AVATARS {stats['avatars']}    MODE {mode}", UI_DIM)
        surface.blit(detail, (WIDTH // 2 - detail.get_width() // 2, 272))
        mode_hint = self.text(
            self.font_tiny,
            "1  STANDARD     2  CLASSIC     ·     STARTS A NEW RUN",
            (255, 220, 120))
        surface.blit(mode_hint,
                     (WIDTH // 2 - mode_hint.get_width() // 2, 298))
        pygame.draw.line(surface, (48, 56, 96), (128, 322), (672, 322), 1)

        controls = (
            "MOVE  ARROWS / A-D    FIRE  SPACE    DASH  DOUBLE-TAP",
            "PAUSE  P   SCORES  L   MUSIC  M   CRT  F3   FULLSCREEN  F11",
        )
        for i, text in enumerate(controls):
            label = self.text(self.font_tiny, text, (255, 220, 120))
            surface.blit(label, (WIDTH // 2 - label.get_width() // 2,
                                 340 + i * 28))

        genre = (self.music_genre or "").upper()
        if not genre or not getattr(self, "music_enabled", True):
            music = "MUSIC OFF"
        elif getattr(self, "music_muted", False):
            music = f"TRACK  {genre}    MUSIC OFF"
        else:
            music = (f"TRACK  {genre}    "
                     f"MUSIC {getattr(self, 'music_volume_percent', 0)}%")
        track = self.text(self.font_small, music, (120, 200, 255))
        surface.blit(track, (WIDTH // 2 - track.get_width() // 2, 404))

        hint = self.text(
            self.font_tiny,
            "L  leaderboard   H  guide   F2  settings   P  resume",
            UI_DIM)
        surface.blit(hint, (WIDTH // 2 - hint.get_width() // 2, 446))

    def draw_gameover_overlay(self, surface: pygame.Surface) -> None:
        """Fade the game-over card in over the death explosion."""
        fade = min(1.0, getattr(self, "game_over_time", 0.0) / GAMEOVER_FADE)
        story = getattr(self, "story", None)
        # Everything on this card is frozen once the run ends; only the fade
        # alpha changes.  Repainting the full-screen layer every frame was
        # pure waste, so keep it and swap it in with a new alpha.
        signature = (
            self.score, self.wave, self.last_rank, self.last_daily_rank,
            id(story), bool(getattr(self, "story_loading", False)),
            self.avatars_killed, self.shots_fired, self.shots_hit,
            self.bunker_cells_shot, self.bunker_cells_total,
            getattr(self, "run_mode", getattr(self, "mode", "standard")),
        )
        layer = getattr(self, "_gameover_layer", None)
        if layer is None or getattr(self, "_gameover_sig", None) != signature:
            layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            layer.fill((6, 8, 20, 228))
            header = pygame.Rect(34, 52, 732, 170)
            pygame.draw.rect(layer, (10, 13, 30), header, border_radius=10)
            pygame.draw.rect(layer, (46, 54, 92), header, width=1,
                             border_radius=10)
            self.draw_gameover_header(layer)
            self.story_panel_rect = None
            self.story_link_rect = None
            if story is not None:
                self.draw_gameover_story(layer, story)
            elif getattr(self, "story_loading", False):
                self.draw_gameover_loading(layer)
            else:
                self.draw_gameover_fallback(layer)
            hint = self.text(self.font_small,
                             "press ENTER to play again", (255, 220, 120))
            mode_hint = self.text(
                self.font_tiny,
                "1  STANDARD     2  CLASSIC     ·     SWITCH + START NEW RUN",
                (255, 220, 120))
            hint_line = "C  copy result      L  scores      H  help"
            if story is not None:
                hint_line = ("← / →  NASA story      C  copy result      "
                             "L  scores      H  help")
            scores_hint = self.text(self.font_tiny, hint_line, UI_DIM)
            layer.blit(hint, (WIDTH // 2 - hint.get_width() // 2, 516))
            layer.blit(mode_hint,
                       (WIDTH // 2 - mode_hint.get_width() // 2, 540))
            layer.blit(scores_hint,
                       (WIDTH // 2 - scores_hint.get_width() // 2, 564))
            self._gameover_layer = layer
            self._gameover_sig = signature
            self._gameover_panel = self.story_panel_rect
            self._gameover_link = self.story_link_rect
        else:
            self.story_panel_rect = getattr(self, "_gameover_panel", None)
            self.story_link_rect = getattr(self, "_gameover_link", None)
        layer.set_alpha(int(255 * fade))
        surface.blit(layer, (0, 0))

    def draw_gameover_header(self, surface: pygame.Surface) -> None:
        stats = self.run_stats()
        title = self.text(self.font_big, "GAME OVER", (255, 110, 130))
        score = self.text(
            self.font_mid,
            f"SCORE {self.score}   WAVE {self.wave}",
            UI_COLOR)
        badge = self.grade_rating(self.run_grade(), 15)
        total = score.get_width() + 10 + badge.get_width()
        score_x = (WIDTH - total) // 2
        score_y = 128
        badge_y = score_y + (score.get_height() - badge.get_height()) // 2
        mode = MODE_LABELS.get(
            getattr(self, "run_mode", getattr(self, "mode", "standard")),
            "STANDARD")
        line = self.text(
            self.font_small,
            f"AVATARS {stats['avatars']}   BUNKER {stats['bunker']:.1f}%   "
            f"ACC {stats['accuracy']:.1f}%   MODE {mode}", UI_COLOR)
        if self.last_rank is not None:
            rank = self.text(self.font_mid,
                             f"NEW HIGH SCORE  #{self.last_rank}",
                             (255, 225, 120))
        elif self.last_daily_rank is not None:
            rank = self.text(
                self.font_tiny,
                "OUTSIDE THE MODE TOP 100 · SAVED TO TODAY'S DAILY BOARD",
                UI_DIM)
        else:
            rank = self.text(self.font_small,
                             "DID NOT MAKE THE TOP 100", UI_DIM)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 68))
        surface.blit(score, (score_x, score_y))
        surface.blit(badge, (score_x + score.get_width() + 10, badge_y))
        surface.blit(line, (WIDTH // 2 - line.get_width() // 2, 166))
        surface.blit(rank, (WIDTH // 2 - rank.get_width() // 2, 190))

    def draw_gameover_fallback(self, surface: pygame.Surface) -> None:
        """The story card's slot when the NASA feed did not answer."""
        panel = pygame.Rect(34, 222, 732, 288)
        pygame.draw.rect(surface, (14, 18, 38), panel, border_radius=10)
        pygame.draw.rect(surface, (46, 54, 92), panel, width=1,
                         border_radius=10)
        title = self.text(self.font_mid, "NO TRANSMISSION", UI_DIM)
        sub = self.text(self.font_small,
                        "The NASA story feed did not answer this run.", UI_DIM)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 336))
        surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 378))

    def draw_gameover_loading(self, surface: pygame.Surface) -> None:
        """The story card's slot while the background feed is still working."""
        panel = pygame.Rect(34, 222, 732, 288)
        pygame.draw.rect(surface, (14, 18, 38), panel, border_radius=10)
        pygame.draw.rect(surface, (46, 54, 92), panel, width=1,
                         border_radius=10)
        title = self.text(self.font_mid, "FETCHING TRANSMISSION…",
                          (130, 200, 255))
        sub = self.text(self.font_small,
                        "The NASA story will appear here when it arrives.",
                        UI_DIM)
        surface.blit(title, (WIDTH // 2 - title.get_width() // 2, 336))
        surface.blit(sub, (WIDTH // 2 - sub.get_width() // 2, 378))


    def draw_record_banner(self, surface: pygame.Surface) -> None:
        """A flashing marquee that scrolls the new record across the arena."""
        remaining = self.record_banner_time
        if remaining <= 0:
            return
        elapsed = RECORD_BANNER_TIME - remaining
        fade = min(1.0, remaining / 0.30)
        height = 88
        top = 232

        band = pygame.Surface((WIDTH, height), pygame.SRCALPHA)
        band.fill((12, 9, 24, int(176 * fade)))
        surface.blit(band, (0, top))

        flash = int(elapsed / 0.11) % 2 == 0
        colour = (255, 246, 205) if flash else (255, 197, 92)
        pygame.draw.rect(surface, colour, (0, top, WIDTH, 2))
        pygame.draw.rect(surface, colour, (0, top + height - 2, WIDTH, 2))

        text = (f"  *  NEW HIGH SCORE  {self.record_banner_score:05d}"
                f"  *  ")
        tile = self.font_mid.render(text, True, colour)
        tile.set_alpha(int(255 * fade))
        width = max(1, tile.get_width())
        offset = int(elapsed * RECORD_BANNER_SCROLL) % width
        baseline = top + height // 2 - tile.get_height() // 2
        x = -offset
        while x < WIDTH:
            surface.blit(tile, (x, baseline))
            x += width

    def draw_gameover_story(self, surface: pygame.Surface, story) -> None:
        """The NASA story card in the game-over panel slot."""
        panel = pygame.Rect(34, 222, 732, 288)
        # Marks the NASA story panel that the CRT pass leaves unfiltered.
        self.story_panel_rect = panel
        pygame.draw.rect(surface, (14, 18, 38), panel, border_radius=10)
        pygame.draw.rect(surface, (46, 54, 92), panel, width=1, border_radius=10)

        box = pygame.Rect(48, 234, 320, 180)
        image = getattr(story, "image", None)
        if image is not None:
            surface.blit(image, box.topleft)
        else:
            pygame.draw.rect(surface, (24, 28, 52), box)
            nasa = self.font_mid.render("NASA", True, UI_DIM)
            surface.blit(nasa, (box.centerx - nasa.get_width() // 2,
                                box.centery - nasa.get_height() // 2))
        pygame.draw.rect(surface, (60, 70, 110), box, width=1)

        heading_lines = wrap_text(self.font_small, story.title, 368, 3)
        for i, text in enumerate(heading_lines):
            label = self.font_small.render(text, True, (255, 225, 140))
            surface.blit(label, (384, 234 + i * 22))

        summary_y = 234 + len(heading_lines) * 22 + 16
        # Leave room for the attribution (460) and link (482) rows.
        max_lines = max(0, (452 - summary_y) // 17)
        for i, text in enumerate(wrap_text(
                self.font_tiny, story.summary, 368, max_lines)):
            label = self.font_tiny.render(text, True, UI_COLOR)
            surface.blit(label, (384, summary_y + i * 17))

        kind = getattr(story, "kind", "")
        read_time = getattr(story, "read_time", "")
        attribution = "NASA"
        if kind:
            attribution += f" · {kind}"
        if read_time:
            attribution += f" · {read_time}"
        label = self.font_tiny.render(attribution, True, UI_DIM)
        surface.blit(label, (48, 460))

        link = getattr(story, "link", "") or ""
        if link:
            click = self.font_tiny.render("click to open", True, UI_DIM)
            surface.blit(click, (752 - click.get_width(), 460))

        text = link
        if text.startswith("https://"):
            text = text[len("https://"):]
        elif text.startswith("http://"):
            text = text[len("http://"):]
        lines = wrap_text(self.font_tiny, text, 704, 1)
        text = lines[0] if lines else ""
        if text:
            label = self.font_tiny.render(text, True, (130, 200, 255))
            surface.blit(label, (48, 482))
            text_width = label.get_width()
            pygame.draw.line(surface, (90, 130, 170),
                             (48, 498), (48 + text_width, 498), 1)
            self.story_link_rect = pygame.Rect(48, 482, text_width, 17)
        else:
            self.story_link_rect = None

    def canvas_point(self, window_size, pos):
        """Map a window pixel back onto the 800x600 canvas."""
        sw, sh = window_size
        if (sw, sh) == (WIDTH, HEIGHT):
            return pos
        scale = min(sw / WIDTH, sh / HEIGHT)
        w = max(1, int(WIDTH * scale))
        h = max(1, int(HEIGHT * scale))
        ox = (sw - w) // 2
        oy = (sh - h) // 2
        return ((pos[0] - ox) / scale, (pos[1] - oy) / scale)
