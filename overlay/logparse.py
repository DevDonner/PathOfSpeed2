"""Parse PoE2 Client.txt lines into event dicts. Shared by the overlay and tools/logdump.py."""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

GAME_LOG = Path("Path of Exile 2") / "logs" / "Client.txt"


def _steam_libraries(steam: Path) -> list[Path]:
    """Steam library folders listed in libraryfolders.vdf (games can live on any drive)."""
    vdf = steam / "steamapps" / "libraryfolders.vdf"
    try:
        text = vdf.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [Path(m.replace("\\\\", "\\")) for m in re.findall(r'"path"\s+"([^"]+)"', text)]


def log_candidates() -> list[Path]:
    """Where Client.txt usually is: $POE2_LOG, Steam libraries, the standalone client."""
    out: list[Path] = []
    if env := os.environ.get("POE2_LOG"):
        out.append(Path(env))
    pf86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    steams = [pf86 / "Steam", pf / "Steam"]
    for lib in [s for steam in steams for s in _steam_libraries(steam)] + steams:
        out.append(lib / "steamapps" / "common" / GAME_LOG)
    out += [pf86 / "Grinding Gear Games" / GAME_LOG, pf / "Grinding Gear Games" / GAME_LOG]
    for drive in "CDEFGH":
        for base in ("SteamLibrary", r"Games\Steam", r"Program Files (x86)\Steam", "Steam"):
            out.append(Path(f"{drive}:\\") / base / "steamapps" / "common" / GAME_LOG)
        out.append(Path(f"{drive}:\\") / "Games" / GAME_LOG)
    return list(dict.fromkeys(out))


def find_log() -> Path | None:
    """The newest Client.txt found, or None (then pass --log or set POE2_LOG)."""
    found = [p for p in log_candidates() if p.is_file()]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


DEFAULT_LOG = find_log()

# "2026/11/30 07:22:46 ***** LOG FILE OPENING *****" - written each time the game starts.
SESSION_RE = re.compile(r"^(?P<date>\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \*+ LOG FILE OPENING \*+")

# 2026/11/30 07:39:13 14294812 2caa22f9 [DEBUG Client 2844] message
LINE_RE = re.compile(
    r"^(?P<date>\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) (?P<ms>\d+) (?P<hash>[0-9a-f]+) "
    r"\[(?P<lvl>[A-Z]+) Client (?P<pid>\d+)\] (?P<msg>.*)$"
)

# (event type, regex on message). First match wins.
RULES: list[tuple[str, re.Pattern[str]]] = [
    ("area_generated", re.compile(r'^Generating level (?P<area_level>\d+) area "(?P<area_id>[^"]+)" with seed (?P<seed>\d+)')),
    ("scene", re.compile(r"^\[SCENE\] Set Source \[(?P<name>[^\]]+)\]")),
    ("loading_screen", re.compile(r"^\[LOADING SCREEN\] \((?P<name>[^)]*)\) Duration = (?P<seconds>[\d.]+) seconds")),
    ("level_up", re.compile(r"^: (?P<character>\S+) \((?P<class>[^)]+)\) is now level (?P<level>\d+)")),
    ("death", re.compile(r"^: (?P<character>\S+) has been slain\.")),
    ("passive_allocated", re.compile(r"^Successfully allocated passive skill id: (?P<id>[^,]+), name: (?P<name>.*)$")),
    ("passive_unallocated", re.compile(r"^Successfully unallocated passive skill id: (?P<id>[^,]+), name: (?P<name>.*)$")),
    ("reward", re.compile(r"^: (?P<character>\S+) has received (?P<reward>.+?)\.?$")),
    ("afk", re.compile(r"^: AFK mode is now (?P<state>ON|OFF)")),
    # Another player arriving or leaving: a name that is certainly not yours.
    ("area_join", re.compile(r"^: (?P<character>\S+) has (?P<action>joined|left) the area")),
    ("system", re.compile(r"^: (?P<text>.+)$")),
    # Connecting to the login server = game start or back from character select.
    ("login", re.compile(r"^Async connecting to (?P<server>\S*login\S*)")),
    ("instance_connect", re.compile(r"^Connecting to instance server at (?P<server>\S+)")),
    ("focus", re.compile(r"^\[WINDOW\] (?P<state>Gained|Lost) focus")),
    ("chat", re.compile(r"^(?P<channel>[#$@%&])(?P<sender>[^:]+): (?P<text>.*)$")),
    # NPC / boss dialogue: "The Bloated Miller: Split you!" (no channel prefix)
    ("dialogue", re.compile(r"^(?P<speaker>[A-Z][^:\[\]]{1,40}): (?P<text>.+)$")),
]

# Noise we never want to print even with --raw. Checked before the dialogue rule,
# because many engine lines also look like "Something: value".
IGNORE = re.compile(
    r"^(\[[^\]]+\]|Tile hash|Doodad hash|Client-Safe Instance ID|Connect time|Got Instance Details|"
    r"InstanceClientSetSelf|Joined guild|Enumerated|Atlas input|Unable to load steam|Selected XInput|"
    r"Failed to |DPI SCALE|Connected to |Async connecting|Connecting to instance)"
)

def parse(line: str) -> dict | None:
    line = line.rstrip("\r\n")
    m = LINE_RE.match(line)
    if not m:
        s = SESSION_RE.match(line)
        return {"time": s["date"], "ms": 0, "type": "session_start"} if s else None
    msg = m["msg"].strip()
    base = {"time": m["date"], "ms": int(m["ms"])}
    for etype, rx in RULES:
        if etype == "dialogue" and IGNORE.match(msg):
            return None
        mm = rx.match(msg)
        if mm:
            if etype == "scene" and mm["name"] in ("(null)", "(unknown)"):
                return None
            return {**base, "type": etype, **mm.groupdict()}
    return {**base, "type": "raw", "msg": msg}



def event_time(ev: dict) -> datetime:
    return datetime.strptime(ev["time"], "%Y/%m/%d %H:%M:%S")
