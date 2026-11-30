"""Load zone tips and popups from data/, and decide which popups fire."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from .state import GameState, act_of, is_town

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@dataclass
class Tip:
    kind: str
    text: str
    conf: str
    src: list[str]


@dataclass
class Zone:
    id: str
    name: str
    act: int
    tips: list[Tip]


@dataclass
class Popup:
    id: str
    when: dict
    text: str
    once: bool
    conf: str


class Guide:
    def __init__(self, data_dir: Path = DATA) -> None:
        self.zones: dict[str, Zone] = {}
        for f in sorted((data_dir / "guide").glob("act*.yaml")):
            doc = yaml.safe_load(f.read_text(encoding="utf-8"))
            for z in doc["zones"]:
                tips = [Tip(t["kind"], t["text"], t["conf"], t.get("src", [])) for t in z.get("tips", [])]
                self.zones[z["id"].lower()] = Zone(z["id"].lower(), z["name"], doc["act"], tips)
        pops = yaml.safe_load((data_dir / "popups.yaml").read_text(encoding="utf-8"))["popups"]
        self.popups = [Popup(p["id"], p["when"], p["text"], p.get("once", False), p.get("conf", "")) for p in pops]

    def zone(self, zone_id: str) -> Zone | None:
        return self.zones.get(zone_id.lower())


def popup_matches(p: Popup, state: GameState, entered_zone: str | None) -> bool:
    """entered_zone: zone id if this check runs on entering a zone, else None (level up)."""
    w, cur = p.when, state.current
    if cur is None:
        return False
    if "zone" in w and (entered_zone is None or w["zone"].lower() != entered_zone):
        return False
    if "act" in w and act_of(cur.zone_id) != w["act"]:
        return False
    lvl = state.level
    if ("level_at_least" in w or "level_below" in w or "below_area_by" in w) and (lvl is None or state.level_stale):
        return False
    if "level_at_least" in w and lvl < w["level_at_least"]:
        return False
    if "level_below" in w and lvl >= w["level_below"]:
        return False
    if "below_area_by" in w:
        if entered_zone is None or is_town(cur.zone_id) or cur.area_level - lvl < w["below_area_by"]:
            return False
    return True


class SeenStore:
    """Remembers which once-only popups each character has seen."""

    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            self.seen: dict[str, list[str]] = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.seen = {}

    def has(self, character: str | None, popup_id: str) -> bool:
        return popup_id in self.seen.get(character or "?", [])

    def add(self, character: str | None, popup_id: str) -> None:
        self.seen.setdefault(character or "?", []).append(popup_id)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.seen, indent=1), encoding="utf-8")


def due_popups(guide: Guide, state: GameState, seen: SeenStore, entered_zone: str | None) -> list[Popup]:
    out = []
    for p in guide.popups:
        if p.once and seen.has(state.character, p.id):
            continue
        if popup_matches(p, state, entered_zone):
            if p.once:
                seen.add(state.character, p.id)
            out.append(p)
    return out
