# Roadmap

Status after the December 2026 feature pass.

## Done

- Chain scoring, wave medals, run grades and leaderboard grades
- Wave scripts: Pincer, Turret Nest, Bunker Siege
- Archetypes: turret, shielder, commander, bomber and mines
- Mutators: FRENZY, OVERCHARGE, CONVOY
- Three rotating bosses with destructible modules
- Standard / Daily / Classic modes with split boards
- Six-page field guide
- Accessibility settings and persisted profile
- Achievements and cosmetic ship palettes
- Headless CI and checked-in play-test/soak bot
- Installable package and `space-invaders` console entry point

## Next

### 1. Performance pass
- Run the normal `main.py` loop on eDP-1 with frame-time logging.
- Profile cover prefetch, CRT scaling, boss glow and help/settings overlays.
- Target stable ~60 fps at 1920×1080.
- Add a benchmark command to `tools/playtest_bot.py` or a separate tool.

### 2. Input and accessibility
- Key rebinding.
- Gamepad/controller support.
- Larger HUD/text option.
- Reduced-motion mode beyond shake/flash toggles.

### 3. Daily challenge rules
- One scored local attempt per date.
- Daily streak tracking.
- Shareable result line.
- Clear “already played today” state.

### 4. More content
- Additional archetypes (weaver, splitter, cloaker, mortar).
- Two more scripts and two more mutators.
- A fourth capital ship or alternate boss phases.
- More module layouts and attack patterns.
- Optional boss-rush wave.

### 5. Distribution
- PyInstaller/AppImage build for Linux.
- Optional Windows build.
- GitHub Release workflow with checksums and changelog.
- Version string and in-game version label.

### 6. Online / sharing
- Optional global leaderboard with a backend and privacy policy.
- Shareable Daily result text.
- Replay/ghost support, if it can stay deterministic and small.
