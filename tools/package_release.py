#!/usr/bin/env python3
"""Build one standalone Space Invaders archive for the current machine."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
RELEASE_DIR = DIST / "release"
STAGE_ROOT = ROOT / "build" / "release-stage"
AVATAR_SHEET = ROOT / "assets" / "avatars.jpg"

PLATFORM_READMES = {
    "linux-x86_64": """\
SPACE INVADERS - Linux x86_64
No Python installation is required.

1. Extract this archive.
2. Open a terminal in the extracted folder.
3. Run:

       chmod +x SpaceInvaders
       ./SpaceInvaders

The executable includes Python, pygame and numpy. Scores, settings and the
profile are saved under ~/.config/space_invaders and
~/.local/share/space_invaders.
""",
    "linux-arm64": """\
SPACE INVADERS - Linux ARM64
No Python installation is required.

1. Extract this archive.
2. Open a terminal in the extracted folder.
3. Run:

       chmod +x SpaceInvaders
       ./SpaceInvaders

The executable includes Python, pygame and numpy. Scores, settings and the
profile are saved under ~/.config/space_invaders and
~/.local/share/space_invaders.
""",
    "windows-x86_64": """\
SPACE INVADERS - Windows x86_64
No Python installation is required.

1. Unzip this archive.
2. Double-click SpaceInvaders.exe.

If Windows SmartScreen appears, choose "More info", then "Run anyway". This
build is not code-signed.

Scores, settings and the profile are saved under your Windows user profile
(%APPDATA% / %LOCALAPPDATA%).
""",
    "macos-apple-silicon": """\
SPACE INVADERS - macOS (Apple Silicon: M1/M2/M3/M4)
No Python installation is required.

1. Unzip this archive.
2. Drag SpaceInvaders.app to Applications if you like.
3. First launch: right-click SpaceInvaders.app, choose Open, then Open again.

This build is not notarized by Apple. If macOS says the app is damaged, run:

       xattr -dr com.apple.quarantine /path/to/SpaceInvaders.app

Scores, settings and the profile are saved under
~/Library/Application Support/space_invaders (profile) and
~/.config/space_invaders (settings).
""",
    "macos-intel": """\
SPACE INVADERS - macOS (Intel and Apple Silicon via Rosetta)
No Python installation is required.

1. Unzip this archive.
2. Drag SpaceInvaders.app to Applications if you like.
3. First launch: right-click SpaceInvaders.app, choose Open, then Open again.

On Apple Silicon, macOS may ask to install Rosetta 2 the first time. You can
install it in advance with:

       softwareupdate --install-rosetta --agree-to-license

This build is not notarized by Apple. If macOS says the app is damaged, run:

       xattr -dr com.apple.quarantine /path/to/SpaceInvaders.app

Scores, settings and the profile are saved under
~/Library/Application Support/space_invaders (profile) and
~/.config/space_invaders (settings).
""",
}


def run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def detect_platform() -> str:
    machine = platform.machine().lower()
    arm = machine in ("aarch64", "arm64")
    if sys.platform.startswith("linux"):
        return "linux-arm64" if arm else "linux-x86_64"
    if sys.platform == "win32":
        return "windows-x86_64"
    if sys.platform == "darwin":
        return "macos-apple-silicon" if arm else "macos-intel"
    raise SystemExit(f"unsupported build platform: {sys.platform} {machine}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_executable() -> None:
    if not AVATAR_SHEET.is_file():
        raise SystemExit(f"missing bundled avatar sheet: {AVATAR_SHEET}")
    command = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean", "--onefile",
        "--name", "SpaceInvaders",
        "--add-data", f"{AVATAR_SHEET}{os.pathsep}assets",
    ]
    if sys.platform in ("win32", "darwin"):
        command.append("--windowed")
    command.append("main.py")
    run(command)


def stage_files(tag: str) -> Path:
    stage = STAGE_ROOT / f"SpaceInvaders-{tag}"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    if sys.platform == "darwin":
        app = DIST / "SpaceInvaders.app"
        if not app.is_dir():
            raise SystemExit(f"PyInstaller did not create {app}")
        # Ad-hoc signing avoids the worst Gatekeeper launch failures.  The
        # bundle is still not notarized, so the README explains right-click
        # Open and the quarantine-removal command.
        subprocess.run(
            ["codesign", "--force", "--deep", "--sign", "-", str(app)],
            check=False)
        run(["ditto", str(app), str(stage / "SpaceInvaders.app")])
    elif sys.platform == "win32":
        exe = DIST / "SpaceInvaders.exe"
        if not exe.is_file():
            raise SystemExit(f"PyInstaller did not create {exe}")
        shutil.copy2(exe, stage / "SpaceInvaders.exe")
    else:
        binary = DIST / "SpaceInvaders"
        if not binary.is_file():
            raise SystemExit(f"PyInstaller did not create {binary}")
        shutil.copy2(binary, stage / "SpaceInvaders")
        (stage / "SpaceInvaders").chmod(0o755)
    (stage / "READ-ME.txt").write_text(
        PLATFORM_READMES[tag], encoding="utf-8")
    shutil.copy2(ROOT / "UNLICENSE", stage / "UNLICENSE")
    return stage


def make_archive(tag: str, stage: Path) -> Path:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    if tag.startswith("linux-"):
        archive = RELEASE_DIR / f"SpaceInvaders-{tag}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(stage, arcname=stage.name)
    elif tag == "windows-x86_64":
        archive = RELEASE_DIR / f"SpaceInvaders-{tag}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in stage.rglob("*"):
                bundle.write(path, path.relative_to(STAGE_ROOT).as_posix())
    else:
        archive = RELEASE_DIR / f"SpaceInvaders-{tag}.zip"
        # ditto preserves the app bundle and executable bits on macOS.
        run(["ditto", "-c", "-k", "--keepParent", str(stage), str(archive)])
    return archive


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--platform", default="auto",
        choices=("auto", *PLATFORM_READMES),
        help="platform tag for the filename (default: detect)")
    parser.add_argument(
        "--skip-build", action="store_true",
        help="reuse the existing PyInstaller output")
    args = parser.parse_args()

    tag = detect_platform() if args.platform == "auto" else args.platform
    expected = detect_platform()
    if tag != expected:
        raise SystemExit(
            f"platform tag {tag!r} does not match this machine ({expected})")
    if not args.skip_build:
        build_executable()
    stage = stage_files(tag)
    archive = make_archive(tag, stage)
    checksum = sha256(archive)
    checksum_file = archive.with_name(archive.name + ".sha256")
    checksum_file.write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")
    print(f"built {archive} ({archive.stat().st_size / 1024 / 1024:.1f} MiB)")
    print(f"sha256 {checksum}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
