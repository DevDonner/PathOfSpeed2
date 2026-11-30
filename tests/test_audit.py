"""Regression tests for the issues found in the v0.6.0 audit."""

import json
import sys

import pytest

from overlay.settings import Settings


# --- AltGr must not trigger Ctrl+Alt hotkeys ------------------------------------------

@pytest.mark.skipif(sys.platform != "win32", reason="Windows hooks")
def test_altgr_is_not_ctrl_alt():
    from overlay.winapi import is_hotkey_combo
    # Windows reports AltGr as Left Ctrl + Right Alt
    assert not is_hotkey_combo(ctrl=True, left_alt=False, right_alt=True, right_ctrl=False)   # AltGr+Q = @
    assert is_hotkey_combo(ctrl=True, left_alt=True, right_alt=False, right_ctrl=False)        # Ctrl + left Alt
    assert is_hotkey_combo(ctrl=True, left_alt=False, right_alt=True, right_ctrl=True)         # right Ctrl + right Alt
    assert not is_hotkey_combo(ctrl=False, left_alt=True, right_alt=False, right_ctrl=False)


# --- the game is found by title AND window class --------------------------------------

@pytest.mark.skipif(sys.platform != "win32", reason="Windows API")
def test_game_detection_uses_window_class(monkeypatch):
    from overlay import winapi
    calls = []
    monkeypatch.setattr(winapi.user32, "FindWindowW", lambda cls, title: calls.append((cls, title)) or 0)
    assert not winapi.game_running()
    assert calls == [("POEWindowClass", "Path of Exile 2")]    # an Explorer window titled the same won't match

    monkeypatch.setattr(winapi.user32, "GetForegroundWindow", lambda: 1234)
    monkeypatch.setattr(winapi, "foreground_title", lambda: "Path of Exile 2")
    monkeypatch.setattr(winapi, "window_class", lambda h: "CabinetWClass")       # File Explorer
    assert not winapi.game_focused()
    monkeypatch.setattr(winapi, "window_class", lambda h: "POEWindowClass")
    assert winapi.game_focused()


# --- settings never silently lost -----------------------------------------------------

def test_settings_save_is_atomic_and_leaves_no_temp(tmp_path):
    s = Settings(tmp_path / "settings.json")
    s["font_scale"] = 140
    s.save()
    assert json.loads((tmp_path / "settings.json").read_text())["font_scale"] == 140
    assert not (tmp_path / "settings.json.tmp").exists()


@pytest.mark.parametrize("content", ["{\"font_scale\": 14", "[1, 2]", "\x00\x00garbage"])
def test_broken_settings_file_is_kept_aside(tmp_path, content):
    f = tmp_path / "settings.json"
    f.write_text(content, encoding="utf-8")
    s = Settings(f)
    assert s["font_scale"] == 100                                     # defaults, still runs
    assert (tmp_path / "settings.json.broken").read_text(encoding="utf-8") == content
    s.save()                                                          # the copy survives the next save
    assert (tmp_path / "settings.json.broken").exists()


def test_old_settings_keep_values_and_gain_new_keys(tmp_path):
    """An update adds settings; the player's own values must stay."""
    f = tmp_path / "settings.json"
    f.write_text(json.dumps({"font_scale": 130, "boxes": {"level": {"bg": "#ff00ff", "width": 411}},
                             "positions": {"level": [900, 300]}, "layout_version": 2}), encoding="utf-8")
    s = Settings(f)
    assert s["font_scale"] == 130 and s.box("level")["bg"] == "#ff00ff" and s.box("level")["width"] == 411
    assert s["positions"] == {"level": [900, 300]}
    assert s["move_panel_pos"] is None and s["check_updates"] is True and s.box("level")["show"] is True


# --- errors are recorded, not silent ----------------------------------------------------

def test_crash_log(tmp_path, monkeypatch):
    from overlay import app as appmod
    shown = []
    monkeypatch.setattr(appmod, "show_error", shown.append)
    old = sys.excepthook
    try:
        appmod.install_crash_log(tmp_path)
        for _ in range(3):
            try:
                raise RuntimeError("boom")
            except RuntimeError:
                sys.excepthook(*sys.exc_info())
    finally:
        sys.excepthook = old
    log = (tmp_path / "crash.log").read_text(encoding="utf-8")
    assert log.count("RuntimeError: boom") == 3 and "PathOfSpeed2 v" in log
    assert len(shown) == 1 and "crash.log" in shown[0]                # told once, not every time


def test_bad_tips_file_gives_a_message(tmp_path, monkeypatch):
    from overlay import app as appmod
    import shutil
    from overlay.paths import data_dir
    data = tmp_path / "data"
    shutil.copytree(data_dir(), data)
    (data / "guide" / "act1.yaml").write_text("zones: [ {id: broken\n", encoding="utf-8")
    from overlay import guide as guidemod
    monkeypatch.setattr(guidemod.Guide.__init__, "__defaults__", (data,))
    shown = []
    monkeypatch.setattr(appmod, "show_error", shown.append)
    log = tmp_path / "Client.txt"
    log.write_text("", encoding="utf-8")
    rc = appmod.main(["--log", str(log), "--settings", str(tmp_path / "s.json"), "--screenshot", str(tmp_path / "x.png")])
    assert rc == 1 and "guide data" in shown[0]


# --- update text from GitHub is escaped and only links to GitHub -----------------------

def test_update_bar_escapes(tmp_path):
    from PySide6.QtWidgets import QApplication
    from overlay.settings_ui import SettingsWindow
    QApplication.instance() or QApplication([])
    w = SettingsWindow(Settings(tmp_path / "s.json"), lambda: None,
                       {k: (lambda: None) for k in ("move", "dock", "reset_popups", "reset_history")},
                       update=("v9<b>x</b>", "https://github.com/a'onmouseover='x"))
    assert "&lt;b&gt;" in w.update_bar.text() and "&#x27;" in w.update_bar.text()
    w.close()


def test_update_rejects_non_github_links(monkeypatch):
    import io
    from overlay import update

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(update.urllib.request, "urlopen",
                        lambda req, timeout: R(json.dumps({"tag_name": "v9", "html_url": "https://evil.test/"}).encode()))
    assert update.fetch_latest() is None


def test_version_in_about(tmp_path):
    from PySide6.QtWidgets import QApplication, QLabel
    from overlay import __version__
    from overlay.settings_ui import SettingsWindow
    QApplication.instance() or QApplication([])
    w = SettingsWindow(Settings(tmp_path / "s.json"), lambda: None,
                       {k: (lambda: None) for k in ("move", "dock", "reset_popups", "reset_history")})
    assert any(f"v{__version__}" in lab.text() for lab in w.findChildren(QLabel))
    w.close()
