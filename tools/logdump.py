"""Follow PoE2's Client.txt and print/record parsed game events.

Read-only: opens the log file for reading and never touches the game.

Usage:
    python tools/logdump.py                 # follow new lines live
    python tools/logdump.py --replay        # parse the whole existing log, then follow
    python tools/logdump.py --replay --no-follow
    python tools/logdump.py --raw           # also print lines no rule matched
    python tools/logdump.py --chat          # include player chat (off by default)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from overlay.logparse import DEFAULT_LOG, parse  # noqa: E402

DUMP_DIR = Path(__file__).resolve().parent.parent / "dumps"

COLORS = {
    "area_generated": "\033[96m", "scene": "\033[36m", "loading_screen": "\033[90m",
    "level_up": "\033[92m", "death": "\033[91m", "passive_allocated": "\033[93m",
    "passive_unallocated": "\033[33m", "reward": "\033[1;92m", "system": "\033[94m", "afk": "\033[90m", "dialogue": "\033[95m", "chat": "\033[37m",
    "focus": "\033[90m", "instance_connect": "\033[90m", "raw": "\033[90m",
}
RESET = "\033[0m"


def fmt(ev: dict) -> str:
    t = ev["type"]
    body = {
        "area_generated": lambda e: f"ENTER {e['area_id']}  (area lvl {e['area_level']}, seed {e['seed']})",
        "scene": lambda e: f"      = {e['name']}",
        "loading_screen": lambda e: f"      load {e['seconds']}s",
        "level_up": lambda e: f"LEVEL {e['character']} ({e['class']}) -> {e['level']}",
        "death": lambda e: f"DEATH {e['character']}",
        "passive_allocated": lambda e: f"PASSIVE + {e['name']} [{e['id']}]",
        "passive_unallocated": lambda e: f"PASSIVE - {e['name']} [{e['id']}]",
        "reward": lambda e: f"REWARD {e['character']}: {e['reward']}",
        "afk": lambda e: f"      AFK {e['state']}",
        "system": lambda e: f"SYS   {e['text']}",
        "dialogue": lambda e: f"NPC   {e['speaker']}: {e['text']}",
        "chat": lambda e: f"CHAT  {e['channel']}{e['sender']}: {e['text']}",
        "focus": lambda e: f"      window {e['state'].lower()} focus",
        "instance_connect": lambda e: f"      instance {e['server']}",
        "raw": lambda e: f"  ?   {e['msg']}",
        "session_start": lambda e: "===== game started =====",
    }[t](ev)
    return f"{COLORS.get(t, '')}{ev['time'][11:]} {body}{RESET}"


def follow(f, poll: float):
    """Yield new lines as they're appended; handles the file being truncated."""
    while True:
        pos = f.tell()
        line = f.readline()
        if line and line.endswith("\n"):
            yield line
            continue
        if line:  # partial line: wait for the rest
            f.seek(pos)
        try:
            if Path(f.name).stat().st_size < pos:
                f.seek(0)
        except FileNotFoundError:
            pass
        time.sleep(poll)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG)
    ap.add_argument("--replay", action="store_true", help="parse existing log contents first")
    ap.add_argument("--no-follow", action="store_true", help="exit after replay")
    ap.add_argument("--raw", action="store_true", help="print unmatched lines")
    ap.add_argument("--chat", action="store_true", help="include player chat")
    ap.add_argument("--focus", action="store_true", help="include window focus events")
    ap.add_argument("--poll", type=float, default=0.1)
    args = ap.parse_args()

    if args.log is None or not args.log.exists():
        print(f"Log not found: {args.log} (pass --log or set POE2_LOG)", file=sys.stderr)
        return 1

    DUMP_DIR.mkdir(exist_ok=True)
    out_path = DUMP_DIR / f"events-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    hidden = {"focus", "instance_connect"} - ({"focus"} if args.focus else set())
    if not args.chat:
        hidden.add("chat")
    if not args.raw:
        hidden.add("raw")

    if sys.platform == "win32":
        import os
        os.system("")  # enable ANSI colors in the Windows console

    print(f"Reading {args.log}\nRecording to {out_path}\n", flush=True)
    with open(args.log, encoding="utf-8", errors="replace") as f, open(out_path, "w", encoding="utf-8") as out:
        if not args.replay:
            f.seek(0, 2)
        lines = f if args.no_follow else follow(f, args.poll)
        try:
            for line in lines:
                ev = parse(line)
                if not ev:
                    continue
                if ev["type"] != "chat":  # never write chat to disk
                    out.write(json.dumps(ev, ensure_ascii=False) + "\n")
                    out.flush()
                if ev["type"] not in hidden:
                    print(fmt(ev), flush=True)
        except KeyboardInterrupt:
            pass
    print(f"\nSaved {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
