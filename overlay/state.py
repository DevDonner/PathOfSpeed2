"""Game state rebuilt from Client.txt events: zone visits, timers, character level, deaths."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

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

    @property
    def current(self) -> Visit | None:
        return self.visits[-1] if self.visits else None

    @property
    def act(self) -> int | None:
        return act_of(self.current.zone_id) if self.current else None

    def zone_total_seconds(self, zone_id: str, now: datetime) -> float:
        return sum(v.seconds(now) for v in self.visits if v.zone_id == zone_id)

    def trim_before(self, t: datetime) -> None:
        """Drop zone history before t (user reset). The current zone stays, timed from t."""
        self.visits = [v for v in self.visits if v.end is None or v.end > t]
        for v in self.visits:
            if v.start < t:
                v.start, v.deaths = t, 0

    def feed(self, ev: dict) -> Change | None:
        t = ev["type"]
        if t == "session_start":
            if self.current and self.current.end is None:
                self.current.end = event_time(ev)
            self.visits.clear()
            self._expect_name = False
            self.level_stale = True
            return Change("session")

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
            self.character, self.char_class, self.level = ev["character"], ev["class"], int(ev["level"])
            self.level_stale = False
            return Change("level", data={"level": self.level})

        if t == "death":
            if self.current:
                self.current.deaths += 1
            return Change("death")

        return None
