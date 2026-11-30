"""Clear-or-skip advice from character level vs area level.

PoE uses an XP "safe band": no XP penalty while your level is within
3 + floor(level / 16) of the area level, on either side. Past that, XP per kill drops
fast. The speedrun rule that follows: inside the band, kill packs on your route;
outside it (too high OR too low), run to the objectives.

Source: the PoE1 formula, which community guides say PoE2 uses too (see README).
`extra` lets the player widen or narrow the band from settings.
"""

from __future__ import annotations

from dataclasses import dataclass

CLEAR, SKIP_OVER, SKIP_UNDER, EDGE, TOWN, UNKNOWN = "clear", "skip_over", "skip_under", "edge", "town", "unknown"


@dataclass
class Advice:
    verdict: str
    label: str
    detail: str
    colour: str
    band: int | None = None
    diff: int | None = None       # your level - area level


def safe_band(level: int, extra: int = 0) -> int:
    return max(0, 3 + level // 16 + extra)


def advise(level: int | None, area_level: int | None, town: bool, extra: int = 0) -> Advice:
    if level is None:
        return Advice(UNKNOWN, "LEVEL ?", "Level up once so the overlay learns your level.", "#9a9a9a")
    if town or area_level is None:
        return Advice(TOWN, "TOWN", "", "#9a9a9a")
    band = safe_band(level, extra)
    diff = level - area_level
    if diff > band:
        return Advice(SKIP_OVER, "SKIP", f"{diff} levels over the area: XP is cut past +{band}. "
                      "Run to the objectives.", "#ffd36b", band, diff)
    if diff < -band:
        return Advice(SKIP_UNDER, "SKIP", f"{-diff} levels under the area: XP is cut past -{band} and "
                      "monsters hit hard. Run to the objectives, catch up somewhere easier.", "#ff9b5b", band, diff)
    if diff == band:
        return Advice(EDGE, "CLEAR", "Top of the XP range: one more level and XP is cut. "
                      "Kill only what's on your route.", "#b6e07a", band, diff)
    return Advice(CLEAR, "CLEAR", f"In the XP range (±{band}). Kill packs on your route, blue packs first.",
                  "#7dff9a", band, diff)
