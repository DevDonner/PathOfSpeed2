"""Is there a newer PathOfSpeed2 on GitHub? Checked once at startup, if the player allows it.

The only request the overlay ever makes: GET the latest release from GitHub's public API.
It sends nothing about the player, just "PathOfSpeed2/<version>" as the User-Agent,
which GitHub requires. Any failure (offline, timeout, rate limit) is silent.
"""

from __future__ import annotations

import json
import re
import urllib.request

from . import __version__

LATEST_API = "https://api.github.com/repos/DevDonner/PathOfSpeed2/releases/latest"
RELEASES_PAGE = "https://github.com/DevDonner/PathOfSpeed2/releases/latest"


def parse_version(v: str) -> tuple[int, ...]:
    """'v1.10.2' -> (1, 10, 2). Anything after the numbers (e.g. '-beta') is ignored."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", v.strip())
    return tuple(int(n) for n in m[1].split(".")) if m else ()


def is_newer(latest: str, current: str = __version__) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def fetch_latest(timeout: float = 5.0) -> tuple[str, str] | None:
    """(tag, release page URL) of the latest release, or None if it can't be had."""
    req = urllib.request.Request(LATEST_API, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"PathOfSpeed2/{__version__}",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
        tag, url = data.get("tag_name"), data.get("html_url") or RELEASES_PAGE
        if not tag or not str(url).startswith("https://github.com/"):
            return None
        return tag, url
    except Exception:   # offline, timeout, rate-limited, bad JSON: never bother the player
        return None


def check(timeout: float = 5.0) -> tuple[str, str] | None:
    """(tag, url) if GitHub has a newer release than this one, else None."""
    latest = fetch_latest(timeout)
    return latest if latest and is_newer(latest[0]) else None
