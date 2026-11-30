"""Game state rebuilt from Client.txt events: zone visits, timers, character level, deaths."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .logparse import event_time

ZONE_ACT_RE = re.compile(r"^g(\d+)_")


def act_of(zone_id: str) -> int | None:
    m = ZONE_ACT_RE.match(zone_id.lower())
    return int(m[1]) if m else None


def is_town(zone_id: str) -> bool:
    return zone_id.lower().endswith("_town") or "hideout" in zone_id.lower()


@dataclass
class Visit:
    zone_id: str          # lowercase area id, e.g. "g1_4"
    seed: str
    area_level: int
    start: datetime
    name: str = ""
    end: datetime | None = None
    deaths: int = 0

    def seconds(self, now: datetime) -> float:
        return ((self.end or now) - self.start).total_seconds()


@dataclass
class Change:
    """What a fed event changed, for the UI to react to."""
    kind: str             # "zone", "level", "death", "session", "login"
    new_zone: bool = False  # zone: True for a new visit, False for a same-instance reload
    data: dict = field(default_factory=dict)


class GameState:
    def __init__(self) -> None:
        self.visits: list[Visit] = []
        self.character: str | None = None
        self.char_class: str | None = None
        self.level: int | None = None
        # True after a (re)login: the log never says which character logged in, so the
        # last known level may belong to someone else until the next level-up confirms it.
        self.level_stale = False
        self._expect_name = False
        # Other players: names seen joining/leaving your area or in party chat. Kept in memory
        # only, never saved. Their level-ups and deaths are not yours, so they're ignored.
        self.others: set[str] = set()
        self.session_start: datetime | None = None   # this game launch ("LOG FILE OPENING")
        self._last_time: str | None = None           # time of the last event, for closing a visit
    @property
    def current(self) -> Visit | None:
        return self.visits[-1] if self.visits else None

    @property
    def act(self) -> int | None:
        return act_of(self.current.zone_id) if self.current else None

    def session_visits(self) -> list[Visit]:
        """Visits since the game was started (history keeps earlier sessions too)."""
        if self.session_start is None:
            return self.visits
        return [v for v in self.visits if v.start >= self.session_start]

    def zone_total_seconds(self, zone_id: str, now: datetime) -> float:
        return sum(v.seconds(now) for v in self.session_visits() if v.zone_id == zone_id)

    def is_mine(self, name: str) -> bool:
        """Is a level-up/death line about the player's own character?
        The log never names the logged-in character, so: never another player's name, and
        once a level-up has shown who you are, only that name until you log in again."""
        if name in self.others:
            return False
        return self.character is None or self.level_stale or name == self.character

    def merge_saved(self, saved: list[Visit]) -> None:
        """Put saved history (earlier sessions) in front of what the log replay rebuilt.
        Where both cover the same time, the log wins."""
        first = self.visits[0].start if self.visits else None
        older = [v for v in saved if first is None or v.start < first]
        for a, b in zip(older, older[1:] + self.visits[:1]):
            if a.end is None:                      # left open when the app closed
                a.end = b.start
        self.visits = older + self.visits

    def trim_before(self, t: datetime) -> None:
        """Drop zone history before t (user reset). The current zone stays, timed from t."""
        self.visits = [v for v in self.visits if v.end is None or v.end > t]
        for v in self.visits:
            if v.start < t:
                v.start, v.deaths = t, 0

    def feed(self, ev: dict) -> Change | None:
        t = ev["type"]
        if t == "session_start":
            # The game was (re)started. History is kept; the last zone ends when the game
            # last wrote to the log, not when it was started again.
            if self.current and self.current.end is None:
                self.current.end = (datetime.strptime(self._last_time, "%Y/%m/%d %H:%M:%S")
                                    if self._last_time else event_time(ev))
            self.session_start = event_time(ev)
            self._expect_name = False
            self.level_stale = True
            self._last_time = ev["time"]
            return Change("session")
        self._last_time = ev["time"]

        if t == "area_join":
            self.others.add(ev["character"])
            return None

        if t == "chat" and ev.get("channel") == "%":      # party chat: the sender is a party member
            self.others.add(ev["sender"].strip().split()[-1].lstrip("<").split(">")[-1])
            return None

        if t == "login":
            self.level_stale = True
            return Change("login")

        if t == "area_generated":
            now = event_time(ev)
            zid, seed = ev["area_id"].lower(), ev["seed"]
            cur = self.current
            self._expect_name = True
            # Same zone + same seed straight after itself = death / checkpoint reload: keep the row.
            if cur and cur.zone_id == zid and cur.seed == seed:
                return Change("zone", new_zone=False, data={"visit": cur})
            if cur and cur.end is None:
                cur.end = now
            v = Visit(zid, seed, int(ev["area_level"]), now)
            self.visits.append(v)
            return Change("zone", new_zone=True, data={"visit": v})

        if t == "scene" and self._expect_name and self.current:
            # The first scene name after "Generating level" is the zone's display name.
            # Later ones (e.g. "Act 1" from opening the world map) are ignored.
            self._expect_name = False
            if not self.current.name:
                self.current.name = ev["name"]
            return None

        if t == "level_up":
            if not self.is_mine(ev["character"]):
                return None
            self.character, self.char_class, self.level = ev["character"], ev["class"], int(ev["level"])
            self.level_stale = False
            return Change("level", data={"level": self.level})

        if t == "death":
            if not self.is_mine(ev["character"]):
                return None
            if self.current:
                self.current.deaths += 1
            return Change("death")

        return None


class HistoryStore:
    """Zone history kept between runs (history.json in the settings folder).
    Holds zone ids, names, times and death counts only: no character names."""

    LIMIT = 2000

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> list[Visit]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))["visits"]
            return [Visit(r["zone"], r["seed"], int(r["area_level"]), datetime.fromisoformat(r["start"]),
                          r.get("name", ""), datetime.fromisoformat(r["end"]) if r.get("end") else None,
                          int(r.get("deaths", 0))) for r in rows]
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            return []

    def save(self, visits: list[Visit]) -> None:
        rows = [{"zone": v.zone_id, "seed": v.seed, "area_level": v.area_level, "name": v.name,
                 "start": v.start.isoformat(), "end": v.end.isoformat() if v.end else None,
                 "deaths": v.deaths} for v in visits[-self.LIMIT:]]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps({"version": 1, "visits": rows}, indent=0), encoding="utf-8")
        os.replace(tmp, self.path)
