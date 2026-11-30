"""Where the overlay's files live, from source or as the packaged PathOfSpeed2.exe.

From source: the repository folder. As an exe: the folder the exe is in, so the guide
data next to it stays editable and settings are kept beside it (nothing is written to
the registry or anywhere else on the PC).
"""

from __future__ import annotations

import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):          # PyInstaller exe
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """data/ next to the exe if the player has it (editable), else the copy inside the exe."""
    beside = app_dir() / "data"
    if beside.is_dir() or not getattr(sys, "frozen", False):
        return beside
    return Path(getattr(sys, "_MEIPASS", app_dir())) / "data"


ROOT = app_dir()
STATE_DIR = ROOT / "state"
