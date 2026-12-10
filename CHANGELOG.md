# Changelog

## 2026-12-10

### Modes and boards
- Standard and Classic are now the only playable modes; the Daily mode,
  fixed Daily seed, one-attempt rule and practice runs are gone.
- Daily is a read-only board of every run scored today from either mode,
  mixed by score and tagged cyan `STANDARD` or green `CLASSIC`.
- Standard and Classic keep separate top-100 boards. A run posts to its mode
  board when it qualifies and always posts to today's Daily board.
- Daily rows outside a mode's top 100 are still kept on the Daily board.
- Old Daily-mode rows migrate to Standard-tagged Daily rows.
- Mode selection is `1` Standard / `2` Classic; Daily remains available as a
  score-screen tab.
- `1` / `2` also switch mode from the pause and settings screens, and any
  switch there or on game over starts a fresh run immediately.

### UI and help
- The enemies help page now includes the bouncing, fading roamer badge with
  its points range and a fallback icon when the avatar sheet is unavailable.

### Trailer
- Added a 30-second **FACE MASQUERADERS** trailer at
  `docs/trailer/space_invaders_trailer.mp4` covering Standard, Classic, the
  field guide, leaderboards, power-ups, roamers and a capital-ship fight.
  Gameplay scenes run the real collision loop, so kills, bunker erosion,
  life loss and boss damage are genuine.
- Closing card is a letterboxed cinematic title card backed by one of the
  game's procedurally painted paperback covers, with an orange two-line
  title, award laurels, badges and a 50% larger billing block; the no-Python
  line is gone.
- Added `tools/make_trailer.py` to rerender the trailer deterministically on
  the focused monitor.

### Distribution
- Self-contained PyInstaller builds for Linux x86_64/ARM64, Windows x86_64
  and macOS (Intel, runs on Apple Silicon through Rosetta), published as
  GitHub Release downloads.
- The avatar sheet is bundled with source and standalone builds, with the
  home-directory sheet still taking priority.
- Release archives include a platform-specific `READ-ME.txt`, `UNLICENSE` and
  SHA-256 checksums.

## 2026-12-09

### Scoring and flow
- Chains multiply kill points up to ×8.
- Wave medals: gold/silver/bronze with score bonuses.
- S–D run grades and a leaderboard grade column.
- Wave intro cards, medal details, and game-over grade.

### Enemies and waves
- Enemy archetypes: turret, shielder, commander, bomber.
- Pincer, Turret Nest and Bunker Siege wave scripts.
- FRENZY, OVERCHARGE and CONVOY mutators from wave 9.
- Bomber mines, commander aura and module-style weak points.

### Capital ships
- Three rotating bosses: Sentinel, Hive and Dreadnought.
- Optional destructible modules with own HP bars, payouts and attack removal.
- Hive spawn sacs feed kamikazes; Dreadnought rails and gated bullet wall.
- Distinct boss bullet palettes.

### Modes and boards
- Standard / Daily / Classic modes.
- Separate top-100 boards per mode; Daily keyed by local date.
- Stable date-derived Daily seeds.
- One scored Daily attempt per local date; later runs are practice.
- Consecutive-day Daily streak tracking.
- `C` on the game-over card copies a compact result line.
- Classic disables dive-bombers, bosses, scripts, mutators, archetypes,
  drifters, capsules, dash and kill chains.
- Classic now uses the original 1978 white invader sprites, green bunker
  bitmap and green arcade cannon.
- Old bare-list leaderboards migrate into Standard.

### UI and accessibility
- Five-star grade ratings (D=1 through S=5) on the game-over card and
  leaderboards; no letter medallions.
- Mode labels on the title, live HUD and game-over card; clearer mode key hint.
- Seven-page field guide on `H`, with cached illustrations for enemies, waves,
  bosses and scoring concepts.
- Settings help page with an OFF/ON colorblind bullet comparison.
- Power-up capsules and the help card now use vector symbols (bolt, three
  bullets, repair cross) instead of R/T/B letters.
- Settings card on `F2`: shake, flashes, colorblind bullets, ship palette, CRT.
- Persisted settings and profile files.
- Separate score-screen board tabs with `←` / `→`.

### Profile and cosmetics
- Local profile with milestone totals.
- Ten achievements.
- Cosmetic ship palettes: Classic, Ice, Solar and Violet.
- Palette changes ship, HUD lives, dash chevrons, death burst and warp trail.

### Stability fixes
- Added a 0.10 s post-dash invulnerability grace so a bullet sitting at the
  dash endpoint cannot hit on the final frame.
- Cover painting no longer reads the display surface format from its worker
  thread; all cover surfaces use explicit 32-bit depth.
- Cover workers are joined before `pygame.quit()` and before daily-mode
  prefetcher replacement.
- Added shutdown regression coverage to the selftest.

### Tooling and release hygiene
- GitHub Actions headless selftest workflow (20 s and 90 s).
- Checked-in invincible play-test/soak bot in `tools/playtest_bot.py`.
- Checked-in FPS benchmark in `tools/fps_check.py`.
- Installable `pyproject.toml` with a `space-invaders` console entry point.
- Tag-driven GitHub release workflow for wheels and sdists.
- README screenshots, roadmap and CI badge.
- Public-domain release under The Unlicense.
- Private vulnerability reporting guidance and `SECURITY.md`.
