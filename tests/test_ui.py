"""UI behaviour tests: the real overlay windows, driven headless (QT_QPA_PLATFORM=offscreen).

These cover the things a player does: hotkeys, scrolling, settings, dragging.
"""

import ctypes
import sys
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QScrollArea, QSpinBox

from overlay.app import Controller
from overlay.guide import Guide, SeenStore
from overlay.settings import Settings
from overlay.settings_ui import SettingsWindow
from overlay.state import GameState

app = QApplication.instance() or QApplication([])


def L(t, msg, tag="[DEBUG Client 1]"):
    return f"2026/11/30 {t} 1 a {tag} {msg}"


def enter(t, zid, seed, lvl, name):
    return [L(t, f'Generating level {lvl} area "{zid}" with seed {seed}'),
            L(t, f"[SCENE] Set Source [{name}]", "[INFO Client 1]")]


@pytest.fixture
def ctl(tmp_path):
    c = Controller(Guide(), GameState(), SeenStore(tmp_path / "seen.json"), Settings(tmp_path / "settings.json"))
    # g1_2 (Clearfell) has several tips; level 3 character
    for raw in enter("07:00:00", "G1_1", "1", 1, "The Riverbank") + enter("07:05:00", "G1_2", "2", 3, "Clearfell"):
        c.on_line(raw)
    c.on_line(L("07:06:00", ": Tester (Warrior) is now level 3", "[INFO Client 1]"))
    c.live = True
    c.tips_shown_at = datetime.now()
    c.render_all()
    c.update_visibility()
    app.processEvents()
    yield c
    for p in c.p.values():
        p.close()
    c.grid.close()
    c.move_panel.close()


def press(c, name):
    c.on_hotkey(name)
    app.processEvents()


# --- Ctrl+Alt+T --------------------------------------------------------------------

def test_tips_toggle_resizes_every_press(ctl):
    tips = ctl.p["tips"]
    expanded_h = tips.height()
    assert ctl.tips_expanded and "tips hidden" not in ctl.tips_label.text()
    for i in range(6):                               # the bug: worked once, then lagged a press behind
        press(ctl, "tips")
        if i % 2 == 0:
            assert not ctl.tips_expanded and "tips hidden" in ctl.tips_label.text()
            assert tips.height() < expanded_h, f"press {i + 1}: box didn't shrink"
        else:
            assert ctl.tips_expanded
            assert tips.height() == expanded_h, f"press {i + 1}: box didn't grow back"
        # the box is exactly as tall as its content needs: nothing clipped
        assert tips.height() >= tips.layout().totalHeightForWidth(tips.width())


def test_box_under_tips_follows_resize(ctl):
    tips, level = ctl.p["tips"], ctl.p["level"]
    level.move(tips.x(), tips.y() + tips.height() + ctl.s["gap"])       # join level under tips
    press(ctl, "tips")
    assert level.y() == tips.y() + tips.height() + ctl.s["gap"]
    press(ctl, "tips")
    assert level.y() == tips.y() + tips.height() + ctl.s["gap"]


def test_hotkey_hook_fires_every_press(monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows hooks")
    from overlay import winapi
    fired = []
    hooks = winapi.Hooks(on_hotkey=fired.append, on_scroll=lambda d: None,
                         hotkeys={0x54: "tips"}, scroll_enabled=lambda: True)
    held = {winapi.VK_CONTROL: True, winapi.VK_MENU: True, winapi.VK_LMENU: True}
    monkeypatch.setattr(winapi, "_down", lambda vk: held.get(vk, False))
    kb = winapi.KBDLLHOOKSTRUCT(vkCode=0x54)
    for _ in range(5):
        assert hooks._keyboard(0, winapi.WM_SYSKEYDOWN, ctypes.addressof(kb)) == 1   # swallowed
    assert fired == ["tips"] * 5
    held.clear()                                     # plain T: goes to the game, no hotkey
    hooks._keyboard(0, winapi.WM_KEYDOWN, ctypes.addressof(kb))
    assert fired == ["tips"] * 5


# --- tips never disappear ---------------------------------------------------------

def test_tips_auto_collapse_setting(ctl):
    ctl.tips_shown_at = datetime.now() - timedelta(seconds=999)
    ctl.s["tips_auto_collapse"] = False
    ctl.refresh_clock()
    assert ctl.tips_expanded, "tips collapsed although auto-collapse is off"
    ctl.s["tips_auto_collapse"] = True
    ctl.refresh_clock()
    assert not ctl.tips_expanded


# --- Alt+scroll ---------------------------------------------------------------------

def test_scroll_direction(ctl):
    for i in range(15):
        ctl.on_line(enter(f"07:{10 + i}:00", f"G1_{3 + i % 2}", str(100 + i), 5, "Zone")[0])
    ctl.s["history_rows"] = 10
    ctl.on_scroll(-120)                              # wheel down = older = further down the list
    assert ctl.history_offset == 1
    ctl.on_scroll(+120)
    assert ctl.history_offset == 0
    ctl.on_scroll(+120)                              # can't go above the newest
    assert ctl.history_offset == 0
    ctl.s["invert_scroll"] = True
    ctl.on_scroll(+120)
    assert ctl.history_offset == 1
    for _ in range(50):
        ctl.on_scroll(+120)
    assert ctl.history_offset == len(ctl.state.visits) - 10


# --- per-box settings ---------------------------------------------------------------

def test_box_defaults_match_previous_look(ctl):
    css = ctl.p["tips"].card.styleSheet()
    assert "rgba(12, 12, 16, 200)" in css and "font-size: 10.0pt" in css
    assert "rgba(60, 40, 10, 200)" in ctl.p["popup"].card.styleSheet()


def test_box_settings_are_independent(ctl):
    b = ctl.s.box("tips")
    b.update(bg="#40485a", bg_alpha=235, font=140, border=False)
    old_h = ctl.p["tips"].height()
    ctl.settings_changed()
    app.processEvents()
    css = ctl.p["tips"].card.styleSheet()
    assert "rgba(64, 72, 90, 235)" in css and "font-size: 14.0pt" in css and "border: none" in css
    assert ctl.p["tips"].height() > old_h, "bigger text should make the tips box taller"
    hcss = ctl.p["header"].card.styleSheet()
    assert "rgba(12, 12, 16, 200)" in hcss and "font-size: 10.0pt" in hcss


def test_box_width_and_hide(ctl):
    ctl.s.box("history")["width"] = 350
    ctl.s.box("level")["show"] = False
    ctl.settings_changed()
    assert ctl.p["history"].width() == 350
    assert not ctl.p["level"].isVisible()


def test_level_box_text(ctl):
    assert "Level: <b>3</b>" in ctl.lvl_label.text()
    assert "Area: <b>3</b>" in ctl.lvl_label.text()


# --- settings window ----------------------------------------------------------------

def test_settings_window_has_no_scrolling_and_ignores_wheel(ctl):
    ctl.open_settings()
    w = ctl.settings_window
    assert not w.findChildren(QScrollArea)
    assert w.sizeHint().height() < 900, "should fit on screen without scrolling"
    assert not w.tabs.usesScrollButtons() and w.tabs.count() == 7      # every tab visible, no arrows
    assert w.tabs.tabBar().sizeHint().width() <= w.sizeHint().width()
    spin = w.findChildren(QSpinBox)[0]
    before = spin.value()
    ev = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, -120),
                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(spin, ev)
    assert spin.value() == before
    w.close()


def test_settings_window_changes_apply(ctl):
    ctl.open_settings()
    w = ctl.settings_window
    w._set(["boxes", "tips", "font"], 150)
    assert "font-size: 15.0pt" in ctl.p["tips"].card.styleSheet()
    assert Settings(ctl.s.path).box("tips")["font"] == 150       # saved
    w.close()


def test_reset_history_button(ctl):
    assert len(ctl.state.visits) == 2
    ctl.reset_history()
    assert len(ctl.state.visits) == 1 and ctl.s["history_since"]


# --- dragging, grid -----------------------------------------------------------------

def test_drag_free_vs_shift_snap(ctl):
    ctl.set_move_mode(True)
    screen = (0, 0, 2560, 1440)
    ctl.s["grid_size"], ctl.s["grid_snap"] = 40, "edges"
    tl, size = QPoint(1013, 507), (300, 100)
    assert ctl.drag_target(tl, size, set(ctl.p), False, screen) == (1013, 507)       # no Shift: free
    assert ctl.drag_target(tl, size, set(ctl.p), True, screen) == (1020, 500)        # right edge 1320, bottom 600 on lines
    ctl.s["grid_snap"] = "center"
    x, y = ctl.drag_target(tl, size, set(ctl.p), True, screen)
    assert (x + 150) % 40 == 0 and (y + 50) % 40 == 0
    ctl.set_move_mode(False)


def test_grid_hotkey(ctl):
    assert not ctl.grid.isVisible()
    press(ctl, "grid")
    assert ctl.move_mode and ctl.grid.isVisible() and ctl.s["grid_show"]
    press(ctl, "grid")
    assert not ctl.grid.isVisible()
    press(ctl, "move")
    assert not ctl.move_mode


def test_settings_grid_mode_dropdown(ctl):
    ctl.open_settings()
    w = ctl.settings_window
    w.grid_mode.setCurrentIndex(1)
    assert ctl.s["grid_snap"] == "center"
    w.grid_mode.setCurrentIndex(2)
    assert ctl.s["grid_snap"] == "off"
    w.close()


# --- popup placement ---------------------------------------------------------------

def test_default_layout_popup_bottom_left_under_tips(ctl):
    hp, tp, pp, hi = (ctl.p[n] for n in ("header", "tips", "popup", "history"))
    gap = ctl.s["gap"]
    assert tp.x() == hp.x() and tp.y() == hp.y() + hp.height() + gap        # tips under timer
    assert pp.x() == tp.x() and pp.y() == tp.y() + tp.height() + gap        # popup under tips
    assert hi.x() > hp.x() and hi.y() == hp.y()                             # history to the right


def test_hidden_popup_follows_tips(ctl):
    tp, pp = ctl.p["tips"], ctl.p["popup"]
    assert not pp.isVisible()
    for _ in range(3):
        press(ctl, "tips")
        assert pp.y() == tp.y() + tp.height() + ctl.s["gap"], "popup would appear on top of the tips"


def test_popup_grows_downward(ctl):
    pp = ctl.p["popup"]
    top = pp.y()
    ctl.show_popup("Level 28: do the Trial of the Sekhemas for your 1st Ascendancy.")
    ctl.show_popup("A second message that makes the popup taller than one line of text.")
    app.processEvents()
    assert pp.isVisible() and pp.y() == top and pp.height() > 40
    ctl.hide_popup()
    assert not pp.isVisible()


def test_old_layout_moves_popup_under_tips_keeps_other_boxes(tmp_path, monkeypatch):
    monkeypatch.setattr(Controller, "_on_screen", lambda self, pos: True)   # headless screen is 800x600
    f = tmp_path / "settings.json"
    f.write_text('{"anchor": [1502, 17], "positions": {"header": [1502, 0], "tips": [0, 3], '
                 '"history": [1908, 0], "level": [1632, 72], "popup": [989, 53]}}', encoding="utf-8")
    s = Settings(f)
    assert "popup" not in s["positions"] and s["layout_version"] == 2
    c = Controller(Guide(), GameState(), SeenStore(tmp_path / "seen.json"), s)
    try:
        assert (c.p["header"].x(), c.p["header"].y()) == (1502, 0)              # player's own spots kept
        assert (c.p["tips"].x(), c.p["tips"].y()) == (0, 3)
        tp = c.p["tips"]
        assert (c.p["popup"].x(), c.p["popup"].y()) == (0, 3 + tp.height() + c.s["gap"])
    finally:
        for p in c.p.values():
            p.close()


# --- finding Client.txt, exe paths ---------------------------------------------------

def test_resolve_log(tmp_path, monkeypatch):
    from overlay import app as appmod
    errors = []
    monkeypatch.setattr(appmod, "show_error", errors.append)       # no modal dialogs in tests
    s = Settings(tmp_path / "s.json")
    log = tmp_path / "Client.txt"
    log.write_text("x", encoding="utf-8")

    assert appmod.resolve_log(log, s) == log                         # --log
    assert appmod.resolve_log(tmp_path / "nope.txt", s) is None and errors   # --log missing: message, no crash
    s["log_path"] = str(log)
    monkeypatch.setattr(appmod, "DEFAULT_LOG", None)
    assert appmod.resolve_log(None, s) == log                        # picked once before
    s["log_path"] = None
    errors.clear()
    # v1.0.0 crashed here (None.exists()) when auto-detect found nothing
    assert appmod.resolve_log(None, s, ask=False) is None and errors


def test_exe_paths(tmp_path, monkeypatch):
    import sys
    from overlay import paths
    exe_dir = tmp_path / "PathOfSpeed2"
    (exe_dir / "_internal" / "data").mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "PathOfSpeed2.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(exe_dir / "_internal"), raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    assert paths.app_dir() == exe_dir
    assert paths.data_dir() == exe_dir / "_internal" / "data"        # bundled copy
    (exe_dir / "data").mkdir()
    assert paths.data_dir() == exe_dir / "data"                      # editable copy beside the exe wins

    # installed (no state/ beside the exe): settings in %APPDATA%, so they survive updates,
    # whatever install folder the player picked
    assert paths.state_dir() == tmp_path / "Roaming" / "PathOfSpeed2" and not paths.is_portable()
    # portable ZIP (ships a state/ folder): settings stay beside the exe
    (exe_dir / "state").mkdir()
    assert paths.state_dir() == exe_dir / "state" and paths.is_portable()


# --- tips toggle, dormant mode ------------------------------------------------------

def test_turning_auto_collapse_off_shows_tips(ctl):
    press(ctl, "tips")                                   # collapsed (by hand or by the timer)
    assert not ctl.tips_expanded
    ctl.s["tips_auto_collapse"] = False
    ctl.settings_changed()
    assert ctl.tips_expanded and "tips hidden" not in ctl.tips_label.text()
    press(ctl, "tips")                                   # Ctrl+Alt+T still collapses by hand
    ctl.settings_changed()                               # ...and an unrelated change doesn't undo that
    assert not ctl.tips_expanded


def test_dormant_while_game_closed(ctl):
    running = [True]
    ctl.game_running = lambda: running[0]
    changes = []
    ctl.dormant_changed.connect(changes.append)
    ctl.check_game()
    assert not ctl.dormant and ctl.p["header"].isVisible()

    running[0] = False                                   # game closed
    ctl.check_game()
    assert ctl.dormant and changes == [True]
    assert not any(p.isVisible() for p in ctl.p.values()), "boxes should hide while the game is closed"
    assert not ctl.tick.isActive(), "clock should stop while dormant"
    press(ctl, "move")                                   # move mode still shows the boxes to place them
    assert ctl.p["header"].isVisible()
    press(ctl, "move")
    assert not ctl.p["header"].isVisible()

    running[0] = True                                    # game started again
    ctl.check_game()
    assert not ctl.dormant and changes == [True, False]
    assert ctl.p["header"].isVisible() and ctl.tick.isActive()

    ctl.s["hide_without_game"] = False                   # switched off: stays visible without the game
    running[0] = False
    ctl.settings_changed()
    assert not ctl.dormant and ctl.p["header"].isVisible()


def test_hotkeys_pass_through_while_dormant(monkeypatch):
    if sys.platform != "win32":
        pytest.skip("Windows hooks")
    from overlay import winapi
    fired, dormant = [], [True]
    hooks = winapi.Hooks(on_hotkey=fired.append, on_scroll=lambda d: None, hotkeys={0x54: "tips"},
                         scroll_enabled=lambda: True, active=lambda: not dormant[0])
    monkeypatch.setattr(winapi, "_down", lambda vk: vk in (winapi.VK_CONTROL, winapi.VK_MENU, winapi.VK_LMENU))
    kb = winapi.KBDLLHOOKSTRUCT(vkCode=0x54)
    assert hooks._keyboard(0, winapi.WM_SYSKEYDOWN, ctypes.addressof(kb)) != 1   # not swallowed
    assert fired == []
    dormant[0] = False
    assert hooks._keyboard(0, winapi.WM_SYSKEYDOWN, ctypes.addressof(kb)) == 1
    assert fired == ["tips"]


def test_game_running_lookup_is_safe():
    if sys.platform != "win32":
        pytest.skip("Windows")
    from overlay import winapi
    assert isinstance(winapi.game_running(), bool)


# --- update bar ----------------------------------------------------------------------

def _wait(cond, ms=3000):
    import time
    end = time.monotonic() + ms / 1000
    while not cond() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    return cond()


def test_update_bar_shows_when_newer(ctl):
    ctl.start_update_check(check=lambda: ("v9.0.0", "https://example.test/release"))
    assert _wait(lambda: ctl.update_info is not None)
    ctl.open_settings()
    bar = ctl.settings_window.update_bar
    assert not bar.isHidden() and "v9.0.0" in bar.text() and "https://example.test/release" in bar.text()
    assert ctl.settings_window.tabs.currentIndex() == 0          # it's on the main (General) tab
    ctl.settings_window.close()


def test_update_bar_appears_in_open_settings(ctl):
    ctl.open_settings()
    assert ctl.settings_window.update_bar.isHidden()           # up to date: no bar
    ctl.on_update_found("v9.0.0", "https://example.test/release")
    assert not ctl.settings_window.update_bar.isHidden()
    ctl.settings_window.close()


def test_update_check_respects_setting(ctl):
    calls = []
    ctl.s["check_updates"] = False
    ctl.start_update_check(check=lambda: calls.append(1))
    assert not _wait(lambda: bool(calls), ms=300)
    ctl.s["check_updates"] = True
    ctl.start_update_check(check=lambda: calls.append(1))       # up to date -> None
    assert _wait(lambda: bool(calls)) and ctl.update_info is None


# --- move mode: true sizes, move panel ---------------------------------------------

def test_move_mode_keeps_every_box_the_same_size(ctl):
    for name in ctl.p:                                      # borders on and off both
        ctl.s.box(name)["show"] = True
    ctl.settings_changed()
    for border in (True, False):
        for name in ctl.p:
            ctl.s.box(name)["border"] = border
        ctl.settings_changed()
        app.processEvents()
        before = {n: (p.width(), p.height()) for n, p in ctl.p.items()}
        press(ctl, "move")
        assert ctl.move_mode
        during = {n: (p.width(), p.height()) for n, p in ctl.p.items()}
        assert during == before, f"border={border}: {before} -> {during}"
        assert all(p.badge.isVisible() and p.badge.size() == p.size() for p in ctl.p.values() if p.isVisible())
        press(ctl, "move")
        assert {n: (p.width(), p.height()) for n, p in ctl.p.items()} == before
        assert not any(p.badge.isVisible() for p in ctl.p.values())


def test_move_panel_only_in_move_mode(ctl):
    assert not ctl.move_panel.isVisible()
    press(ctl, "move")
    assert ctl.move_panel.isVisible()
    assert not ctl.move_panel.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)   # clickable
    assert "move_panel" not in ctl.visible_rects()          # never snaps or joins with the boxes
    press(ctl, "toggle")                                    # Ctrl+Alt+O hides it with everything else
    assert not ctl.move_panel.isVisible()
    press(ctl, "toggle")
    assert ctl.move_panel.isVisible()
    ctl.move_panel.done.click()                             # Done ends move mode
    app.processEvents()
    assert not ctl.move_mode and not ctl.move_panel.isVisible()


def test_move_panel_grid_controls(ctl):
    press(ctl, "move")
    mp = ctl.move_panel
    assert not mp.grid_show.isChecked() and not ctl.grid.isVisible()
    mp.grid_show.click()
    assert ctl.s["grid_show"] and ctl.grid.isVisible()
    mp.grid_size.setValue(80)
    assert ctl.s["grid_size"] == 80
    mp.grid_snap.setCurrentIndex(1)
    assert ctl.s["grid_snap"] == "center"
    mp.gap.setValue(12)
    assert ctl.s["gap"] == 12
    press(ctl, "grid")                                      # hotkey keeps the checkbox in step
    assert not mp.grid_show.isChecked() and not ctl.grid.isVisible()
    saved = Settings(ctl.s.path)
    assert saved["grid_size"] == 80 and saved["grid_snap"] == "center" and saved["gap"] == 12


def test_move_panel_dock_button(ctl):
    press(ctl, "move")
    ctl.p["level"].move(5, 5)
    ctl.move_panel.dock.click()
    app.processEvents()
    assert ctl.p["level"].pos() != QPoint(5, 5)


def test_move_panel_drag_by_title_saves_position(ctl):
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QEvent
    press(ctl, "move")
    mp = ctl.move_panel
    start = mp.pos()
    t = mp.title
    local = QPointF(t.mapTo(mp, QPoint(5, 5)))
    g = QPointF(mp.mapToGlobal(local.toPoint()))

    def ev(kind, gp):
        return QMouseEvent(kind, QPointF(mp.mapFromGlobal(gp.toPoint())), gp, Qt.MouseButton.LeftButton,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    mp.mousePressEvent(ev(QEvent.Type.MouseButtonPress, g))
    mp.mouseMoveEvent(ev(QEvent.Type.MouseMove, g + QPointF(40, 30)))
    mp.mouseReleaseEvent(ev(QEvent.Type.MouseButtonRelease, g + QPointF(40, 30)))
    assert mp.pos() == start + QPoint(40, 30)
    assert ctl.s["move_panel_pos"] == [mp.x(), mp.y()]


# --- width changes, app-specific hotkeys, saved history ----------------------------------

def test_width_change_moves_joined_box_beside_it(ctl):
    ctl.dock_all()
    app.processEvents()
    header, history = ctl.p["header"], ctl.p["history"]
    assert history.x() == header.x() + header.width() + ctl.s["gap"]
    ctl.s.box("header")["width"] = 520
    ctl.settings_changed()
    app.processEvents()
    assert header.width() == 520
    assert history.x() == header.x() + 520 + ctl.s["gap"]                       # moved, gap kept
    assert ctl.p["level"].x() == history.x()                                    # and the box under it


@pytest.mark.skipif(sys.platform != "win32", reason="Windows hooks")
def test_hotkeys_only_in_game_or_overlay_windows(ctl, monkeypatch):
    from overlay import winapi
    fired = []
    focus = {"game": False, "own": False}
    monkeypatch.setattr(winapi, "game_focused", lambda: focus["game"])
    monkeypatch.setattr(winapi, "own_window_focused", lambda: focus["own"])
    monkeypatch.setattr(winapi, "_down", lambda vk: vk in (winapi.VK_CONTROL, winapi.VK_MENU, winapi.VK_LMENU))
    monkeypatch.setattr(winapi.user32, "CallNextHookEx", lambda *a: 0)
    h = winapi.Hooks(on_hotkey=fired.append, on_scroll=lambda d: None, hotkeys={0x54: "tips"},
                     scroll_enabled=lambda: False,
                     active=lambda: not ctl.dormant and (winapi.game_focused() or winapi.own_window_focused()))
    kb = winapi.KBDLLHOOKSTRUCT(vkCode=0x54)

    def press_t():
        return h._keyboard(0, winapi.WM_KEYDOWN, ctypes.addressof(kb))
    assert press_t() == 0 and fired == []          # another program in front: passed through untouched
    focus["game"] = True
    assert press_t() == 1 and fired == ["tips"]    # game in front: overlay hotkey
    focus["game"], focus["own"] = False, True
    assert press_t() == 1 and fired == ["tips", "tips"]   # settings / move panel in front


def test_history_saved_on_zone_change(tmp_path):
    from overlay.state import HistoryStore
    store = HistoryStore(tmp_path / "history.json")
    c = Controller(Guide(), GameState(), SeenStore(tmp_path / "seen.json"), Settings(tmp_path / "s.json"), store)
    c.live = True
    for raw in enter("07:00:00", "G1_1", "1", 1, "The Riverbank") + enter("07:05:00", "G1_2", "2", 3, "Clearfell"):
        c.on_line(raw)
    assert [v.zone_id for v in store.load()] == ["g1_1", "g1_2"]
    c.reset_history()
    assert [v.zone_id for v in store.load()] == ["g1_2"]
    for p in c.p.values():
        p.close()
    c.grid.close()
    c.move_panel.close()
