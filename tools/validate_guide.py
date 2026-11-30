"""Check the guide data for mistakes.

- every zone id exists in the game's area list (Exile-UI areas 2.json)
- zone names match that list, and the names Client.txt actually logged
- kinds, confidence levels and source keys are valid; verified tips cite 2+ sources
- reports how many tips sit at each confidence level

Usage: python tools/validate_guide.py [--log PATH]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
AREAS = ROOT / "research" / "sources" / "exile-ui" / "areas2.json"
sys.path.insert(0, str(ROOT))
from overlay.logparse import DEFAULT_LOG  # noqa: E402

KINDS = {"route", "reward", "nav", "speed", "skip", "optional", "danger"}
CONFS = {"verified", "single", "disputed", "yours"}


def norm(name: str) -> str:
    return re.sub(r"^the |[^a-z ]", "", name.lower().replace(" of the ", " of ")).strip()


def logged_names(log: Path) -> dict[str, str]:
    """area id -> scene name, as Client.txt recorded them."""
    seen, pending = {}, None
    if log is None or not log.exists():
        return seen
    for line in log.open(encoding="utf-8", errors="replace"):
        m = re.search(r'Generating level \d+ area "([^"]+)"', line)
        if m:
            pending = m[1].lower()
            continue
        m = re.search(r"\[SCENE\] Set Source \[([^\]]+)\]", line)
        if m and pending and m[1] not in ("(null)", "(unknown)"):
            seen[pending] = m[1]
            pending = None
    return seen


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, default=DEFAULT_LOG)
    args = ap.parse_args()

    areas = {a["id"]: a["name"] for act in json.loads(AREAS.read_text(encoding="utf-8")) for a in act}
    sources = set(yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8")))
    logged = logged_names(args.log)
    errors, warnings, confs = [], [], Counter()

    def check_tip(where: str, tip: dict) -> None:
        conf, src = tip.get("conf"), tip.get("src", [])
        if conf not in CONFS:
            errors.append(f"{where}: bad conf {conf!r}")
        if bad := set(src) - sources:
            errors.append(f"{where}: unknown source {bad}")
        if conf == "verified" and len(set(src)) < 2:
            errors.append(f"{where}: 'verified' needs 2+ sources, has {src}")
        if conf in ("single", "disputed") and not src:
            errors.append(f"{where}: {conf} tip has no source")
        if not tip.get("text"):
            errors.append(f"{where}: empty text")
        confs[conf] += 1

    for f in sorted((ROOT / "data" / "guide").glob("act*.yaml")):
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        act = doc["act"]
        for z in doc["zones"]:
            zid, where = z["id"], f"{f.name}:{z['id']}"
            if zid not in areas:
                errors.append(f"{where}: zone id not in game area list")
            elif norm(areas[zid]) != norm(z["name"]):
                warnings.append(f"{where}: name {z['name']!r} vs area list {areas[zid]!r}")
            if zid in logged and norm(logged[zid]) != norm(z["name"]):
                errors.append(f"{where}: name {z['name']!r} but Client.txt logged {logged[zid]!r}")
            if not zid.startswith(f"g{act}_"):
                errors.append(f"{where}: zone is not in act {act}")
            for i, tip in enumerate(z["tips"]):
                if tip.get("kind") not in KINDS:
                    errors.append(f"{where}[{i}]: bad kind {tip.get('kind')!r}")
                check_tip(f"{where}[{i}]", tip)

    pops = yaml.safe_load((ROOT / "data" / "popups.yaml").read_text(encoding="utf-8"))["popups"]
    for p in pops:
        where = f"popups:{p['id']}"
        if (z := p["when"].get("zone")) and z not in areas:
            errors.append(f"{where}: zone id {z} not in game area list")
        check_tip(where, p)

    confirmed = sorted(k for k in logged if k in areas)
    print(f"Zone names confirmed against your Client.txt: {len(confirmed)} ({', '.join(confirmed)})")
    print("Tips by confidence: " + ", ".join(f"{k}={v}" for k, v in sorted(confs.items())))
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print("OK" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
