"""User settings, saved to settings.json in the settings folder (see paths.py). Missing keys fall back to DEFAULTS."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

PANELS = ["header", "tips", "history", "level", "popup"]
PANEL_TITLES = {"header": "Zone timer", "tips": "Zone tips", "history": "Zone history",
                "level": "Clear or skip", "popup": "Popups"}
KINDS = ["route", "reward", "speed", "nav", "skip", "optional", "danger"]
WIDTHS = {"header": 400, "tips": 400, "history": 270, "level": 270, "popup": 400}


def _box(name: str) -> dict:
    popup = name == "popup"
    return {
        "show": True,
        "width": WIDTHS[name],
        "bg": "#3c280a" if popup else "#0c0c10",   # background colour
        "bg_alpha": 200,                           # 0-255
        "font": 100,                               # % on top of the global text size
        "border": True,
    }


DEFAULTS: dict = {
    "font_scale": 100,          # %, global text size (each box has its own % on top)
    "opacity": 100,             # %, whole overlay incl. text
    "boxes": {p: _box(p) for p in PANELS},
    "hide_without_game": True,  # hide and go dormant while Path of Exile 2 isn't running
    "check_updates": True,      # ask GitHub once at startup whether a newer version exists
    "tips_auto_collapse": True,
    "tips_collapse_seconds": 45,
    "tip_kinds": {k: True for k in KINDS},
    "show_conf": True,
    "popup_seconds": 12,
    "history_rows": 10,
    "invert_scroll": False,     # default: wheel down = older zones (further down the list)
    "snap_distance": 16,        # px, box-to-box edge snapping (while Shift is held)
    "gap": 6,
    "grid_show": False,         # draw the grid in move mode
    "grid_size": 40,
    "grid_snap": "edges",       # "edges": box edges to lines, "center": box centre to lines, "off"
    "move_panel_pos": None,     # where the move-mode panel was dragged to
    "xp_band_extra": 0,
    "log_path": None,           # Client.txt the player picked, when auto-detect found none
    "history_since": None,      # "YYYY-mm-dd HH:MM:SS": zone history reset point
    "anchor": None,             # [x, y] of the default layout
    "positions": {},            # panel -> [x, y] top-left
    "layout_version": 2,        # 2: popup under the tips, grows downward
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if k not in out:
            continue
        if isinstance(out[k], dict) and isinstance(v, dict) and k != "positions":
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _migrate(raw: dict) -> dict:
    if "x" in raw and "y" in raw and "anchor" not in raw:   # single-window version
        raw["anchor"] = [raw["x"], raw["y"]]
    boxes = raw.setdefault("boxes", {})
    for n, w in raw.pop("widths", {}).items():               # one shared settings block per kind
        boxes.setdefault(n, {}).setdefault("width", w)
    for n, v in raw.pop("show", {}).items():
        boxes.setdefault(n, {}).setdefault("show", v)
    if "bg_alpha" in raw:
        a = raw.pop("bg_alpha")
        for n in PANELS:
            if n != "popup":
                boxes.setdefault(n, {}).setdefault("bg_alpha", a)
    if raw.get("layout_version", 1) < 2:
        # v1 kept the popup above the timer, stored by its bottom edge. Drop it so the
        # popup lands under the tips box; other boxes keep their places.
        raw.get("positions", {}).pop("popup", None)
        if raw.get("anchor") and "header" in raw.get("positions", {}):
            raw["anchor"] = raw["positions"]["header"]
        raw["layout_version"] = 2
    if raw.get("tips_collapse_seconds") == 0:                 # 0 used to mean "never"
        raw["tips_auto_collapse"], raw["tips_collapse_seconds"] = False, 45
    return raw


class Settings:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("not a settings object")
        except FileNotFoundError:
            raw = {}
        except (ValueError, UnicodeDecodeError):
            # Unreadable: keep a copy for the player instead of overwriting it with defaults.
            try:
                os.replace(path, path.with_name(path.name + ".broken"))
            except OSError:
                pass
            raw = {}
        self.data = _merge(DEFAULTS, _migrate(raw))

    def __getitem__(self, key: str):
        return self.data[key]

    def __setitem__(self, key: str, value) -> None:
        self.data[key] = value

    def box(self, name: str) -> dict:
        return self.data["boxes"][name]

    def save(self) -> None:
        """Write a temp file, then swap it in: a crash mid-save can't leave a half-written file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)
