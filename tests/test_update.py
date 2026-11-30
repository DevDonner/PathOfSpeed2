import io
import json

from overlay import update


def test_parse_and_compare_versions():
    assert update.parse_version("v1.10.2") == (1, 10, 2)
    assert update.parse_version("1.2.0-beta") == (1, 2, 0)
    assert update.parse_version("nonsense") == ()
    assert update.is_newer("v1.3.0", "1.2.0")
    assert update.is_newer("v1.10.0", "1.9.9")          # numeric, not text, comparison
    assert update.is_newer("v2", "1.9.9")
    assert not update.is_newer("v1.2.0", "1.2.0")
    assert not update.is_newer("v1.2", "1.2.0")          # 1.2 == 1.2.0
    assert not update.is_newer("v1.1.9", "1.2.0")         # older release (e.g. you built from main)
    assert not update.is_newer("garbage", "1.2.0")


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_latest_sends_only_version(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout):
        seen["url"], seen["headers"], seen["timeout"] = req.full_url, dict(req.header_items()), timeout
        return FakeResponse(json.dumps({"tag_name": "v9.9.9", "html_url": "https://github.com/DevDonner/PathOfSpeed2/releases/tag/v9.9.9"}).encode())

    monkeypatch.setattr(update.urllib.request, "urlopen", fake_urlopen)
    assert update.fetch_latest() == ("v9.9.9", "https://github.com/DevDonner/PathOfSpeed2/releases/tag/v9.9.9")
    assert seen["url"] == update.LATEST_API and seen["timeout"] == 5.0
    assert seen["headers"]["User-agent"] == f"PathOfSpeed2/{update.__version__}"
    assert set(seen["headers"]) == {"User-agent", "Accept"}            # nothing else about the player
    assert update.check() == ("v9.9.9", "https://github.com/DevDonner/PathOfSpeed2/releases/tag/v9.9.9")


def test_fetch_failures_are_silent(monkeypatch):
    def boom(req, timeout):
        raise OSError("offline")
    monkeypatch.setattr(update.urllib.request, "urlopen", boom)
    assert update.fetch_latest() is None and update.check() is None
    monkeypatch.setattr(update.urllib.request, "urlopen", lambda req, timeout: FakeResponse(b"{not json"))
    assert update.fetch_latest() is None
