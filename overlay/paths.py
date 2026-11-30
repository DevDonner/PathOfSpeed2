"""Where the overlay's files live, from source or as the packaged PathOfSpeed2.exe.

Program files (the exe, its data/ folder) live wherever the player installed or unzipped them.
Settings live in one of two places:

- installed (Setup.exe): %APPDATA%\\PathOfSpeed2, so they survive updates and reinstalls,
  whatever folder the player picked for the program;
- portable (ZIP): a `state` folder next to the exe. The ZIP ships with that folder, and its
  presence is what makes a copy portable.

From source, settings stay in the repository's state/ folder. Nothing is written to the
registry or to Windows startup.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "PathOfSpeed2"


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))          # running as PyInstaller exe


def app_dir() -> Path:
    if frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """data/ next to the exe if the player has it (editable), else the copy inside the exe."""
    beside = app_dir() / "data"
    if beside.is_dir() or not frozen():
        return beside
    return Path(getattr(sys, "_MEIPASS", app_dir())) / "data"


def user_settings_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / APP_NAME


def state_dir() -> Path:
    portable = app_dir() / "state"
    if not frozen() or portable.is_dir():
        return portable
    return user_settings_dir()


def is_portable() -> bool:
    return state_dir() == app_dir() / "state"


ROOT = app_dir()
STATE_DIR = state_dir()
