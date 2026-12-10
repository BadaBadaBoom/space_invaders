# Space Invaders — play without Python

These builds are self-contained: Python, pygame and numpy are already inside.
Download **one** file for your computer.

| Your computer | Download this file |
| --- | --- |
| Windows 10 / 11 (Intel or AMD) | [SpaceInvaders-windows-x86_64.zip](https://github.com/BadaBadaBoom/space_invaders/releases/latest/download/SpaceInvaders-windows-x86_64.zip) |
| macOS, Apple Silicon (M1–M4) | [SpaceInvaders-macos-apple-silicon.zip](https://github.com/BadaBadaBoom/space_invaders/releases/latest/download/SpaceInvaders-macos-apple-silicon.zip) |
| macOS, Intel | [SpaceInvaders-macos-intel.zip](https://github.com/BadaBadaBoom/space_invaders/releases/latest/download/SpaceInvaders-macos-intel.zip) |
| Linux, x86_64 | [SpaceInvaders-linux-x86_64.tar.gz](https://github.com/BadaBadaBoom/space_invaders/releases/latest/download/SpaceInvaders-linux-x86_64.tar.gz) |
| Linux, ARM64 | [SpaceInvaders-linux-arm64.tar.gz](https://github.com/BadaBadaBoom/space_invaders/releases/latest/download/SpaceInvaders-linux-arm64.tar.gz) |

The source-code ZIP/tarball is **not** the playable download. It needs Python
and is meant for development.

## How to run

### Windows
1. Unzip the download.
2. Double-click `SpaceInvaders.exe`.
3. If SmartScreen appears: **More info → Run anyway**. The build is not
   code-signed.

### macOS
1. Unzip the download.
2. Drag `SpaceInvaders.app` to Applications if you like.
3. First launch: **right-click `SpaceInvaders.app` → Open → Open**.
4. If macOS says the app is damaged, open Terminal and run:

   ```bash
   xattr -dr com.apple.quarantine /path/to/SpaceInvaders.app
   ```

The macOS builds are ad-hoc signed but not notarized by Apple.

### Linux
1. Extract the archive.
2. Open a terminal in the extracted folder.
3. Run:

   ```bash
   chmod +x SpaceInvaders
   ./SpaceInvaders
   ```

## Checksums

Download [`SHA256SUMS.txt`](https://github.com/BadaBadaBoom/space_invaders/releases/latest/download/SHA256SUMS.txt)
if you want to verify the files. Each archive also contains `READ-ME.txt` and
the project's `UNLICENSE`.

Scores are local to your computer. Standard and Classic have separate top-100
boards, and the Daily board mixes today's runs from both modes.
