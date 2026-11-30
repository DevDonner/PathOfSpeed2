"""PathOfSpeed2 overlay: zone timer, tips, zone history, clear-or-skip advice and popups,
each in its own panel that can be moved and snapped together.

Read-only: follows Client.txt, never touches the game process or sends it input.

Hotkeys (global):
    Alt + mouse wheel   scroll zone history (only while PoE2 is the active window)
    Ctrl+Alt+S          settings
    Ctrl+Alt+M          move mode: drag boxes freely; hold Shift to snap (grid + box edges),
                        Ctrl+drag moves every box joined to the one you grab
    Ctrl+Alt+G          show / hide the grid (turns move mode on)
    Ctrl+Alt+T          expand / collapse the current zone's tips
    Ctrl+Alt+O          hide / show the overlay
    Ctrl+Alt+Q          quit

Run:  python -m overlay                      (follows the default Client.txt)
      python -m overlay --log path\\to\\Client.txt
"""

from __future__ import annotations

import argparse
import html
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from . import layout
from .guide import Guide, SeenStore, due_popups
from .logparse import DEFAULT_LOG, parse
from .settings import PANEL_TITLES, PANELS, Settings
from .settings_ui import SettingsWindow
from .move_panel import MoveBadge, MovePanel
from .state import Change, GameState, HistoryStore, act_of, is_town
from .xp import advise

from .paths import STATE_DIR
REPLAY_BYTES = 8 * 1024 * 1024   # on start, replay at most the last 8 MB of the log

KIND_STYLE = {  # label, colour
    "route": ("ROUTE", "#9fd3ff"), "reward": ("REWARD", "#7dff9a"), "speed": ("SPEED", "#ffd36b"),
    "nav": ("NAV", "#c8b6ff"), "skip": ("SKIP", "#9a9a9a"), "optional": ("OPT", "#b0b0b0"),
    "danger": ("DANGER", "#ff7b7b"),
}
CONF_MARK = {"verified": "", "single": " <span style='color:#888'>(1 src)</span>",
             "disputed": " <span style='color:#e0a050'>(disputed)</span>",
             "yours": " <span style='color:#6bd0ff'>(yours)</span>"}


def fmt_dur(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class LogFollower(QObject):
    """Polls Client.txt for new complete lines."""
    line = Signal(str)

    def __init__(self, path: Path, poll_ms: int = 200) -> None:
        super().__init__()
        self.path, self.pos = path, 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.poll_ms = poll_ms

    def replay(self) -> list[str]:
        """Return the tail of the existing log and start following from its end."""
        with open(self.path, "rb") as f:
            size = f.seek(0, 2)
            start = max(0, size - REPLAY_BYTES)
            f.seek(start)
            data = f.read()
        if start:
            data = data.split(b"\n", 1)[-1]   # drop the partial first line
        complete, _, partial = data.rpartition(b"\n")
        self.pos = size - len(partial)
        return complete.decode("utf-8", errors="replace").splitlines()

    def start(self) -> None:
        self.timer.start(self.poll_ms)

    def poll(self) -> None:
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return
        if size < self.pos:      # log was truncated / replaced
            self.pos = 0
        if size == self.pos:
            return
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            data = f.read(size - self.pos)
        complete, sep, _ = data.rpartition(b"\n")
        if not sep:
            return
        self.pos += len(complete) + 1
        for raw in complete.decode("utf-8", errors="replace").splitlines():
            self.line.emit(raw)


def rect_of(w: QWidget) -> layout.Rect:
    g = w.geometry()
    return g.x(), g.y(), g.width(), g.height()


class Panel(QWidget):
    """One frameless, click-through, always-on-top box. Sizes itself to its content."""

    def __init__(self, ctl: "Controller", name: str) -> None:
        super().__init__()
        self.ctl, self.name = ctl, name
        self.setWindowTitle(f"PathOfSpeed2 - {PANEL_TITLES[name]}")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.click_through = True
        self._apply_flags()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QFrame()
        outer.addWidget(self.card)
        self.body = QVBoxLayout(self.card)
        self.body.setSpacing(2)
        # Move mode outline + name: drawn on top, outside the layout, so the box keeps its real size.
        self.badge = MoveBadge(self, PANEL_TITLES[name])

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.badge.follow()

    def label(self, text: str = "", rich: bool = False, wrap: bool = False) -> QLabel:
        lab = QLabel(text)
        lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lab.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
        lab.setWordWrap(wrap)
        return lab

    def _apply_flags(self) -> None:
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        if self.click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)

    def set_click_through(self, on: bool) -> None:
        if on == self.click_through:
            return
        self.click_through = on
        visible = self.isVisible()
        self._apply_flags()
        if visible:
            self.show()

    def fit(self) -> None:
        """Size to the wrapped content at the configured width (no clipping)."""
        w = self.ctl.s.box(self.name)["width"]
        self.ensurePolished()           # stylesheet fonts must be applied before measuring
        for lab in self.findChildren(QLabel):
            lab.ensurePolished()
        lay = self.layout()
        # Drop cached size hints, or the size lags one text change behind
        # (this was the "Ctrl+Alt+T works once" bug).
        QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        self.body.invalidate()
        lay.invalidate()
        lay.activate()
        h = lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()
        h = max(h, 10)
        if (w, h) == (self.width(), self.height()):
            return
        old = rect_of(self)
        self.setFixedSize(w, h)
        self.ctl.panel_resized(self, old, rect_of(self))

    # dragging in move mode
    def mousePressEvent(self, e) -> None:  # noqa: N802
        if not self.click_through and e.button() == Qt.MouseButton.LeftButton:
            ctrl = bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
            self.ctl.drag_start(self, e.globalPosition().toPoint(), ctrl)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        shift = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        self.ctl.drag_move(e.globalPosition().toPoint(), shift)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self.ctl.drag_end()


class GridOverlay(QWidget):
    """Full-screen, click-through grid drawn behind the boxes in move mode."""

    def __init__(self, ctl: "Controller") -> None:
        super().__init__()
        self.ctl = ctl
        self.setWindowTitle("PathOfSpeed2 - Grid")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
                            | Qt.WindowType.WindowTransparentForInput)

    def cover(self, screen) -> None:
        self.setGeometry(screen.geometry())

    def paintEvent(self, e) -> None:  # noqa: N802
        size = self.ctl.s["grid_size"]
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 40))
        w, h = self.width(), self.height()
        for i, x in enumerate(range(0, w, size)):
            p.setPen(QColor(224, 176, 80, 110 if i % 4 == 0 else 45))
            p.drawLine(x, 0, x, h)
        for i, y in enumerate(range(0, h, size)):
            p.setPen(QColor(224, 176, 80, 110 if i % 4 == 0 else 45))
            p.drawLine(0, y, w, y)
        p.setPen(QColor(120, 200, 255, 160))           # screen centre lines
        p.drawLine(w // 2, 0, w // 2, h)
        p.drawLine(0, h // 2, w, h // 2)
        p.end()


class Controller(QObject):
    hotkey = Signal(str)
    scrolled = Signal(int)
    dormant_changed = Signal(bool)
    update_found = Signal(str, str)    # tag, release URL; emitted from the update-check thread

    def __init__(self, guide: Guide, state: GameState, seen: SeenStore, settings: Settings,
                 history: HistoryStore | None = None) -> None:
        super().__init__()
        self.guide, self.state, self.seen, self.s = guide, state, seen, settings
        self.history = history          # None: don't keep history between runs (tests)
        self.history_offset = 0
        self.tips_expanded = True
        self.tips_shown_at: datetime | None = None
        self.move_mode = False
        self.hidden = False
        self.live = False
        self.dormant = False       # Path of Exile 2 isn't running: everything hidden and idle
        self.game_running = None   # callable -> bool, set by main() on Windows
        self._drag = None
        self._settling = False     # True while positions are set programmatically
        self.popup_texts: list[str] = []

        self.p: dict[str, Panel] = {}
        # header
        hp = self.p["header"] = Panel(self, "header")
        row = QHBoxLayout()
        self.zone_label = hp.label("Waiting for a zone...", wrap=True)
        self.timer_label = hp.label("0:00")
        row.addWidget(self.zone_label, 1)
        row.addWidget(self.timer_label, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        hp.body.addLayout(row)
        self.sub_label = hp.label(wrap=True)
        hp.body.addWidget(self.sub_label)
        # tips
        tp = self.p["tips"] = Panel(self, "tips")
        self.tips_label = tp.label(rich=True, wrap=True)
        tp.body.addWidget(self.tips_label)
        # history
        hi = self.p["history"] = Panel(self, "history")
        self.hist_title = hi.label()
        self.hist_label = hi.label(rich=True)
        hi.body.addWidget(self.hist_title)
        hi.body.addWidget(self.hist_label)
        # clear / skip
        lv = self.p["level"] = Panel(self, "level")
        self.lvl_label = lv.label(rich=True, wrap=True)
        self.verdict_label = lv.label(rich=True, wrap=True)
        lv.body.addWidget(self.lvl_label)
        lv.body.addWidget(self.verdict_label)
        # popup: sits under the tips by default and grows downward
        pp = self.p["popup"] = Panel(self, "popup")
        self.popup_label = pp.label(rich=True, wrap=True)
        pp.body.addWidget(self.popup_label)
        self.popup_timer = QTimer(self, singleShot=True, timeout=self.hide_popup)

        self.settings_window: SettingsWindow | None = None
        self.update_info: tuple[str, str] | None = None
        self.update_found.connect(self.on_update_found, Qt.ConnectionType.QueuedConnection)
        self.grid = GridOverlay(self)
        self.move_panel = MovePanel(self)
        self.tick = QTimer(self, timeout=self.refresh_clock)
        self.tick.start(500)
        self.watch = QTimer(self, timeout=self.check_game)     # started by main() when it can detect the game
        self._auto_collapse_was = self.s["tips_auto_collapse"]
        self.hotkey.connect(self.on_hotkey, Qt.ConnectionType.QueuedConnection)
        self.scrolled.connect(self.on_scroll, Qt.ConnectionType.QueuedConnection)

        self.apply_style()
        self.render_all()
        self.restore_positions()

    # ----- settings / style ---------------------------------------------------
    def fs(self, pt: float, box: str) -> str:
        return f"{pt * self.s['font_scale'] / 100 * self.s.box(box)['font'] / 100:.1f}pt"

    def apply_style(self) -> None:
        for p in self.p.values():
            b = self.s.box(p.name)
            c = QColor(b["bg"])
            alpha = max(b["bg_alpha"], 150) if self.move_mode else b["bg_alpha"]
            bg = f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"
            # The border stays the same in move mode: a different width would change the box's size.
            if not b["border"]:
                border = "none"
            elif p.name == "popup":
                border = "2px solid #e0b050"
            else:
                border = "1px solid rgba(200,170,110,90)"
            p.card.setStyleSheet(f"QFrame {{background-color: {bg}; border: {border}; border-radius: 6px;}}"
                                 f"QLabel {{background: transparent; border: none; color: #e6e0d0;"
                                 f" font-family: 'Segoe UI'; font-size: {self.fs(10, p.name)};}}")
            p.body.setContentsMargins(10, 6, 10, 6)
            p.setWindowOpacity(self.s["opacity"] / 100)
            p.badge.setVisible(self.move_mode)
            p.badge.follow()
        self.zone_label.setStyleSheet(f"font-size: {self.fs(13, 'header')}; font-weight: 700; color: #f0d9a0;")
        self.timer_label.setStyleSheet(f"font-size: {self.fs(22, 'header')}; font-weight: 700; color: #ffffff; font-family: Consolas;")
        self.sub_label.setStyleSheet(f"font-size: {self.fs(9, 'header')}; color: #b8b0a0;")
        self.hist_title.setStyleSheet(f"font-size: {self.fs(9, 'history')}; color: #b8b0a0;")
        self.hist_label.setStyleSheet(f"font-size: {self.fs(9.5, 'history')}; font-family: Consolas;")
        self.popup_label.setStyleSheet(f"color: #ffe7a8; font-size: {self.fs(11, 'popup')}; font-weight: 600;")

    def settings_changed(self) -> None:
        auto = self.s["tips_auto_collapse"]
        if self._auto_collapse_was and not auto and not self.tips_expanded:
            self.tips_expanded = True                  # auto-collapse turned off: show the tips again
            self.tips_shown_at = datetime.now()
        self._auto_collapse_was = auto
        self.check_game()
        self.apply_style()
        self.history_offset = min(self.history_offset, self._max_offset())
        self.render_all()
        self.update_visibility()
        self.update_grid()
        if self.move_panel.isVisible():
            self.move_panel.sync()

    def update_grid(self) -> None:
        if self.move_mode and self.s["grid_show"] and not self.hidden:  # move mode shows boxes even when dormant
            hp = self.p["header"]
            scr = QGuiApplication.screenAt(hp.geometry().center()) or QGuiApplication.primaryScreen()
            self.grid.cover(scr)
            self.grid.show()
            self.grid.update()
            for p in self.p.values():          # boxes above the grid
                if p.isVisible():
                    p.raise_()
        else:
            self.grid.hide()
        if self.move_mode and not self.hidden:
            if not self.move_panel.isVisible():
                self.move_panel.open()
            self.move_panel.raise_()                    # above the grid
        else:
            self.move_panel.hide()

    def open_settings(self) -> None:
        if self.settings_window is not None and not self.settings_window.isVisible():
            self.settings_window.deleteLater()      # rebuild so it shows current values
            self.settings_window = None
        if self.settings_window is None:
            self.settings_window = SettingsWindow(self.s, self.settings_changed, {
                "move": lambda: self.set_move_mode(not self.move_mode),
                "dock": self.dock_all,
                "reset_popups": self.reset_popups,
                "reset_history": self.reset_history,
            }, update=self.update_info)
        self.settings_window.open()

    def on_update_found(self, tag: str, url: str) -> None:
        self.update_info = (tag, url)
        if self.settings_window is not None:
            self.settings_window.show_update(tag, url)
        if getattr(self, "_tray", None) is not None:
            self._tray.setToolTip(f"PathOfSpeed2 - {tag} is available (see Settings)")

    def start_update_check(self, check=None) -> None:
        """Ask GitHub once, in the background, if the player allows it."""
        if not self.s["check_updates"]:
            return
        import threading
        from . import update
        check = check or update.check

        def run() -> None:
            found = check()
            if found:
                self.update_found.emit(*found)
        threading.Thread(target=run, name="update-check", daemon=True).start()

    def reset_history(self) -> None:
        now = datetime.now().replace(microsecond=0)
        self.s["history_since"] = now.strftime("%Y-%m-%d %H:%M:%S")
        self.s.save()
        self.state.trim_before(now)
        self.history_offset = 0
        self.save_history()
        self.render_all()

    def save_history(self) -> None:
        if self.history is not None:
            try:
                self.history.save(self.state.visits)
            except OSError:
                pass                     # e.g. disk full: the overlay keeps working

    def apply_history_reset(self) -> None:
        """After replaying the log on start, re-apply a saved reset point."""
        if self.s["history_since"]:
            self.state.trim_before(datetime.strptime(self.s["history_since"], "%Y-%m-%d %H:%M:%S"))

    def reset_popups(self) -> None:
        self.seen.seen = {}
        self.seen.path.unlink(missing_ok=True)

    # ----- visibility / positions --------------------------------------------
    def check_game(self) -> None:
        """Go dormant while Path of Exile 2 isn't running; wake up when it starts."""
        if self.game_running is None:
            return
        dormant = bool(self.s["hide_without_game"]) and not self.game_running()
        if dormant == self.dormant:
            return
        self.dormant = dormant
        if dormant:
            self.tick.stop()
            self.popup_texts.clear()
        else:
            self.tick.start(500)
            self.render_all()
        self.update_visibility()
        self.update_grid()
        self.dormant_changed.emit(dormant)

    def wanted(self, name: str) -> bool:
        if self.hidden or not self.s.box(name)["show"]:
            return False
        if self.dormant and not self.move_mode:
            return False
        if name == "popup":
            return bool(self.popup_texts) or self.move_mode
        return True

    def update_visibility(self) -> None:
        for name, p in self.p.items():
            want = self.wanted(name)
            if want and not p.isVisible():
                p.show()
                p.fit()
            elif not want and p.isVisible():
                p.hide()

    def visible_rects(self, exclude: set[str] = frozenset()) -> dict[str, layout.Rect]:
        return {n: rect_of(p) for n, p in self.p.items() if n not in exclude and self.wanted(n)}

    def placed_rects(self, exclude: set[str] = frozenset()) -> dict[str, layout.Rect]:
        """Every enabled box, including the popup while it's hidden waiting for a message:
        it must still follow the tips box so it never appears on top of it."""
        return {n: rect_of(p) for n, p in self.p.items()
                if n not in exclude and not self.hidden and self.s.box(n)["show"]}

    def screen_rect(self, pt: QPoint) -> layout.Rect:
        scr = QGuiApplication.screenAt(pt) or QGuiApplication.primaryScreen()
        g = scr.geometry()
        return g.x(), g.y(), g.width(), g.height()

    def default_anchor(self) -> tuple[int, int]:
        if self.s["anchor"]:
            return tuple(self.s["anchor"])
        geo = QGuiApplication.primaryScreen().availableGeometry()
        return geo.left() + 20, geo.top() + int(geo.height() * 0.22)

    def popup_spot(self) -> tuple[int, int]:
        """Default popup place: bottom left, joined under the tips box."""
        tp = self.p["tips"]
        return tp.x(), tp.y() + tp.height() + self.s["gap"]

    def dock_all(self) -> None:
        """Default layout. Left column: timer, tips, popup. Right column: history, clear/skip."""
        x, y = self.default_anchor()
        gap, w = self.s["gap"], {n: self.s.box(n)["width"] for n in PANELS}
        for p in self.p.values():
            p.fit()
        self._settling = True
        hp, tp, hi, lv, pp = (self.p[n] for n in ("header", "tips", "history", "level", "popup"))
        hp.move(x, y)
        tp.move(x, y + hp.height() + gap)
        pp.move(*self.popup_spot())
        hi.move(x + w["header"] + gap, y)
        lv.move(x + w["header"] + gap, y + hi.height() + gap)
        self._settling = False
        self.save_positions()

    def restore_positions(self) -> None:
        pos = self.s["positions"]
        for p in self.p.values():
            p.fit()
        main = [n for n in PANELS if n != "popup"]
        if not all(n in pos for n in main) or not self._on_screen({n: pos[n] for n in main}):
            self.dock_all()
            return
        self._settling = True
        for n in main:
            self.p[n].move(*pos[n])
        # the popup is placed after the tips, so a missing popup position (new, or from an
        # older version where it sat above the timer) lands joined under the tips box
        self.p["popup"].move(*(pos["popup"] if "popup" in pos else self.popup_spot()))
        self._settling = False

    def _on_screen(self, pos: dict) -> bool:
        return all(QGuiApplication.screenAt(QPoint(x + 20, y + 5)) for x, y in pos.values())

    def save_positions(self) -> None:
        self.s["positions"] = {n: [p.x(), p.y()] for n, p in self.p.items()}
        hp = self.p["header"]
        self.s["anchor"] = [hp.x(), hp.y()]
        self.s.save()

    def panel_resized(self, panel: Panel, old: layout.Rect, new: layout.Rect) -> None:
        if self._settling or not panel.isVisible() or self._drag:
            return
        others = self.placed_rects(exclude={panel.name})
        for name, (x, y) in layout.push(panel.name, old, new, others, self.s["gap"]).items():
            self.p[name].move(x, y)

    # ----- move mode / dragging ----------------------------------------------
    def set_move_mode(self, on: bool) -> None:
        self.move_mode = on
        for p in self.p.values():
            p.set_click_through(not on)
        self.apply_style()
        self.render_all()
        self.update_visibility()
        self.update_grid()
        if not on:
            self.save_positions()

    def drag_start(self, panel: Panel, gpos: QPoint, with_group: bool) -> None:
        names = layout.group(panel.name, self.visible_rects(), self.s["gap"]) if with_group else {panel.name}
        self._drag = (panel, gpos - panel.pos(), {n: self.p[n].pos() - panel.pos() for n in names})

    def drag_target(self, top_left: QPoint, size: tuple[int, int], exclude: set[str], snapping: bool,
                    screen: layout.Rect) -> tuple[int, int]:
        """Free placement unless snapping (Shift held): then grid lines and box edges attract."""
        if not snapping:
            return top_left.x(), top_left.y()
        grid = None
        if self.s["grid_snap"] != "off":
            grid = (self.s["grid_size"], self.s["grid_snap"], screen[0], screen[1])
        r = (top_left.x(), top_left.y(), *size)
        others = list(self.visible_rects(exclude=exclude).values())
        return layout.snap(r, others, self.s["snap_distance"], self.s["gap"], screen, grid)

    def drag_move(self, gpos: QPoint, snapping: bool = False) -> None:
        if not self._drag:
            return
        panel, off, rel = self._drag
        x, y = self.drag_target(gpos - off, (panel.width(), panel.height()), set(rel), snapping,
                                self.screen_rect(gpos))
        for n, d in rel.items():
            self.p[n].move(QPoint(x, y) + d)

    def drag_end(self) -> None:
        if self._drag:
            self._drag = None
            self.save_positions()

    # ----- hotkeys -----------------------------------------------------------
    def on_hotkey(self, name: str) -> None:
        if name == "toggle":
            self.hidden = not self.hidden
            self.update_visibility()
            self.update_grid()
        elif name == "grid":
            self.s["grid_show"] = not self.s["grid_show"]
            self.s.save()
            if not self.move_mode and self.s["grid_show"]:
                self.set_move_mode(True)          # the grid is only useful while moving boxes
            self.update_grid()
            self.move_panel.sync()
        elif name == "move":
            self.set_move_mode(not self.move_mode)
        elif name == "settings":
            self.open_settings()
        elif name == "tips":
            self.tips_expanded = not self.tips_expanded
            self.tips_shown_at = datetime.now() if self.tips_expanded else None
            self.render_tips()
        elif name == "quit":
            QApplication.quit()

    def _max_offset(self) -> int:
        return max(0, len(self.state.visits) - self.s["history_rows"])

    def on_scroll(self, delta: int) -> None:
        # The newest zone is the top row, so older zones are further down:
        # wheel down (negative delta) = older, unless inverted in settings.
        steps = 1 if delta < 0 else -1
        if self.s["invert_scroll"]:
            steps = -steps
        self.history_offset = min(self._max_offset(), max(0, self.history_offset + steps))
        self.render_history()

    # ----- game events -------------------------------------------------------
    def on_line(self, raw: str) -> None:
        ev = parse(raw)
        if not ev:
            return
        change = self.state.feed(ev)
        if change and self.live:
            if change.kind in ("zone", "death", "session"):
                self.save_history()
            self.on_change(change)

    def on_change(self, c: Change) -> None:
        if c.kind == "zone":
            if c.new_zone:
                self.history_offset = 0
                self.tips_expanded = True
                self.tips_shown_at = datetime.now()
                self.render_all()
                cur = self.state.current
                # The zone's display name arrives one line later; popups only need the id.
                for p in due_popups(self.guide, self.state, self.seen, cur.zone_id):
                    self.show_popup(p.text)
            else:
                self.render_all()
        elif c.kind == "level":
            for p in due_popups(self.guide, self.state, self.seen, None):
                self.show_popup(p.text)
            self.render_header()
            self.render_level()
        elif c.kind in ("death", "session", "login"):
            self.render_all()

    def show_popup(self, text: str) -> None:
        self.popup_texts.append(text)
        self.render_popup()
        self.update_visibility()
        self.popup_timer.start(self.s["popup_seconds"] * 1000)

    def hide_popup(self) -> None:
        self.popup_texts.clear()
        self.render_popup()
        self.update_visibility()

    # ----- rendering ---------------------------------------------------------
    def render_all(self) -> None:
        self.render_header()
        self.render_tips()
        self.render_history()
        self.render_level()
        self.render_popup()

    def refresh_clock(self) -> None:
        cur = self.state.current
        if cur and cur.name and self.zone_label.text() != self._zone_title():
            self.render_all()   # the zone name arrived after the zone event
        secs = self.s["tips_collapse_seconds"]
        if (self.s["tips_auto_collapse"] and self.tips_expanded and self.tips_shown_at
                and (datetime.now() - self.tips_shown_at).total_seconds() > secs):
            self.tips_expanded = False
            self.render_tips()
        self.render_header()
        self.render_history()

    def _zone_title(self) -> str:
        cur = self.state.current
        if not cur:
            return "Waiting for a zone..."
        z = self.guide.zone(cur.zone_id)
        return cur.name or (z.name if z else cur.zone_id)

    def _lvl_text(self) -> str:
        return f"{self.state.level}{'?' if self.state.level_stale else ''}"

    def render_header(self) -> None:
        now = datetime.now()
        cur = self.state.current
        self.zone_label.setText(self._zone_title())
        if not cur:
            self.timer_label.setText("0:00")
            self.sub_label.setText("Enter a zone in game to start.")
        else:
            self.timer_label.setText(fmt_dur(cur.seconds(now)))
            act = act_of(cur.zone_id)
            bits = [f"Act {act}" if act else cur.zone_id, f"area lvl {cur.area_level}"]
            if self.state.level is not None and not self.wanted("level"):
                bits.append(f"you lvl {self._lvl_text()}")
            if cur.deaths:
                bits.append(f"deaths {cur.deaths}")
            total = self.state.zone_total_seconds(cur.zone_id, now)
            if total - cur.seconds(now) > 1:
                bits.append(f"zone total {fmt_dur(total)}")
            session = self.state.session_visits()
            if session:
                bits.append(f"session {fmt_dur((now - session[0].start).total_seconds())}")
            self.sub_label.setText("  ·  ".join(bits))
        self.p["header"].fit()

    def render_tips(self) -> None:
        cur = self.state.current
        z = self.guide.zone(cur.zone_id) if cur else None
        shown = [t for t in (z.tips if z else []) if self.s["tip_kinds"].get(t.kind, True)]
        hidden_kinds = (len(z.tips) - len(shown)) if z else 0
        grey = "<span style='color:#888'>{}</span>"
        if not cur:
            text = grey.format("Tips for each zone show here.")
        elif not shown:
            msg = "Town." if is_town(cur.zone_id) else "No tips for this zone yet."
            if hidden_kinds:
                msg += f" ({hidden_kinds} hidden by tip-type filter)"
            text = grey.format(msg)
        elif not self.tips_expanded:
            text = grey.format(f"{len(shown)} tips hidden · Ctrl+Alt+T to show")
        else:
            rows = []
            for t in shown:
                label, colour = KIND_STYLE.get(t.kind, (t.kind.upper(), "#ccc"))
                mark = CONF_MARK.get(t.conf, "") if self.s["show_conf"] else ""
                rows.append(f"<p style='margin:0 0 4px 0'><b style='color:{colour}'>{label}</b> "
                            f"{html.escape(t.text)}{mark}</p>")
            text = "".join(rows)
        self.tips_label.setText(text)
        self.p["tips"].fit()

    def render_history(self) -> None:
        now = datetime.now()
        visits = self.state.visits
        rows_max = self.s["history_rows"]
        n = len(visits)
        end = n - self.history_offset
        start = max(0, end - rows_max)
        shown = visits[start:end]
        scroll_hint = f"  ({n - end + 1}-{n - start} of {n})" if n > rows_max else ""
        self.hist_title.setText(f"Zone history · Alt+Scroll{scroll_hint}")

        font = QFont("Consolas")
        font.setPointSizeF(float(self.fs(9.5, "history")[:-2]))
        fm = QFontMetrics(font)
        name_room = self.s.box("history")["width"] - 20 - fm.horizontalAdvance("▶ 0:00:00  ")

        rows = []
        for i, v in enumerate(reversed(shown)):
            current = (start + len(shown) - 1 - i) == n - 1
            z = self.guide.zone(v.zone_id)
            name = v.name or (z.name if z else v.zone_id)
            room = name_room - (fm.horizontalAdvance(f" x{v.deaths}") if v.deaths else 0)
            name = html.escape(fm.elidedText(name, Qt.TextElideMode.ElideRight, max(room, 40)))
            colour = "#ffffff" if current else ("#8a8a8a" if is_town(v.zone_id) else "#d8d0c0")
            deaths = f" <span style='color:#ff7b7b'>x{v.deaths}</span>" if v.deaths else ""
            marker = "&#9654;" if current else "&nbsp;"
            rows.append(f"<tr><td style='color:{colour}'>{marker} {name}{deaths}</td>"
                        f"<td align='right' style='color:{colour}; padding-left:8px'>{fmt_dur(v.seconds(now))}</td></tr>")
        if not rows:
            rows = ["<tr><td style='color:#888'>No zones yet this session.</td></tr>"]
        html_text = "<table width='100%' cellspacing='0'>" + "".join(rows) + "</table>"
        if html_text != self.hist_label.text():
            self.hist_label.setText(html_text)
            self.p["history"].fit()

    def render_level(self) -> None:
        cur = self.state.current
        town = bool(cur and is_town(cur.zone_id))
        a = advise(self.state.level, cur.area_level if cur else None, town or not cur, self.s["xp_band_extra"])
        you = self._lvl_text() if self.state.level is not None else "?"
        parts = [f"Level: <b>{you}</b>"]
        if cur and not town:
            parts.append(f"Area: <b>{cur.area_level}</b>")
            if a.band is not None:
                lo, hi = cur.area_level - a.band, cur.area_level + a.band
                parts.append(f"<span style='color:#9a9a9a'>full XP {max(1, lo)}-{hi}</span>")
        self.lvl_label.setText("  ·  ".join(parts))
        self.lvl_label.setStyleSheet(f"font-size: {self.fs(10, 'level')};")
        stale = (" <span style='color:#9a9a9a; font-size:" + self.fs(8.5, 'level') + "'>(level unconfirmed since relog)</span>"
                 if self.state.level_stale and a.band is not None else "")
        if a.verdict == "town":
            v = f"<span style='color:#9a9a9a'>In town.</span>"
        else:
            v = (f"<span style='color:{a.colour}; font-size:{self.fs(16, 'level')}; font-weight:800'>{a.label}</span>"
                 f"<br><span style='color:#d8d0c0'>{html.escape(a.detail)}</span>{stale}")
        self.verdict_label.setText(v)
        self.p["level"].fit()

    def render_popup(self) -> None:
        if self.popup_texts:
            text = "<br><br>".join(html.escape(t) for t in self.popup_texts)
        else:
            text = "<span style='color:#c8b080'>Popups show here.</span>"
        self.popup_label.setText(text)
        self.p["popup"].fit()

    def raise_all(self) -> None:
        if sys.platform == "win32":
            from . import winapi
            for w in [*self.p.values(), self.move_panel]:      # move panel last: above the boxes
                if w.isVisible():
                    winapi.keep_topmost(int(w.winId()))


def tray_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#e0b050"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.setPen(QColor("#16161c"))
    f = QFont("Segoe UI", 28, QFont.Weight.Bold)
    p.setFont(f)
    p.drawText(QRect(0, 0, 64, 64), Qt.AlignmentFlag.AlignCenter, "Q")
    p.end()
    return QIcon(pm)


def show_error(text: str) -> None:
    print(text, file=sys.stderr)
    if QApplication.instance():                # the exe has no console: show it
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(None, "PathOfSpeed2", text)


def install_crash_log(state_dir: Path) -> None:
    """Unexpected errors go to crash.log in the settings folder, and the player is told once.
    The exe has no console, so without this an error would vanish silently."""
    import traceback
    told = []

    def hook(kind, value, tb) -> None:
        text = "".join(traceback.format_exception(kind, value, tb))
        try:
            state_dir.mkdir(parents=True, exist_ok=True)
            with open(state_dir / "crash.log", "a", encoding="utf-8") as f:
                from . import __version__
                f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} PathOfSpeed2 v{__version__}\n{text}\n")
        except OSError:
            pass
        if not told:
            told.append(1)
            show_error("PathOfSpeed2 hit an unexpected error. It will keep running if it can.\n\n"
                       f"{kind.__name__}: {value}\n\nDetails were saved to:\n{state_dir / 'crash.log'}\n"
                       "Please attach that file if you report the problem on GitHub.")
    sys.excepthook = hook


def resolve_log(cli: Path | None, settings: Settings, ask: bool = True) -> Path | None:
    """Client.txt to follow: --log, else the one picked before, else auto-detected,
    else ask the player to pick it once (remembered in settings)."""
    if cli is not None:
        if cli.is_file():
            return cli
        show_error(f"Client.txt not found at:\n{cli}")
        return None
    saved = settings["log_path"]
    if saved and Path(saved).is_file():
        return Path(saved)
    if DEFAULT_LOG is not None:
        return DEFAULT_LOG
    if not ask:
        show_error("Couldn't find Path of Exile 2's Client.txt. Pass --log or set POE2_LOG.")
        return None
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    QMessageBox.information(
        None, "PathOfSpeed2",
        "PathOfSpeed2 couldn't find Path of Exile 2's log file.\n\n"
        "Please pick Client.txt. It's in the game folder, under logs, for example:\n"
        r"...\steamapps\common\Path of Exile 2\logs\Client.txt")
    picked, _ = QFileDialog.getOpenFileName(None, "Pick Path of Exile 2's Client.txt", "",
                                            "Client.txt (Client.txt);;Text files (*.txt)")
    if not picked:
        show_error("No log file picked, so PathOfSpeed2 can't follow the game. Start it again to pick one.")
        return None
    settings["log_path"] = picked
    settings.save()
    return Path(picked)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="PathOfSpeed2: PoE2 campaign speedrun overlay")
    ap.add_argument("--log", type=Path, default=None, help="Client.txt (default: auto-detect)")
    ap.add_argument("--no-hooks", action="store_true", help="don't install global hotkeys")
    ap.add_argument("--screenshot", type=Path, help="render all panels to a PNG after --after seconds, then exit")
    ap.add_argument("--after", type=float, default=2.0)
    ap.add_argument("--settings", type=Path, default=STATE_DIR / "settings.json")
    ap.add_argument("--demo", choices=["move", "popup", "settings"], help="testing: start in this mode")
    args = ap.parse_args(argv)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)       # closing Settings must not quit
    app.setWindowIcon(tray_icon())
    if sys.platform == "win32" and not args.screenshot:
        from . import winapi
        app._instance = winapi.claim_single_instance()
        if app._instance is None:
            show_error("PathOfSpeed2 is already running. Look for the gold Q icon in the system tray.")
            return 0
    if not args.screenshot:
        install_crash_log(STATE_DIR)
    settings = Settings(args.settings)
    log = resolve_log(args.log, settings, ask=not args.screenshot)
    if log is None:
        return 1
    try:
        guide = Guide()
    except Exception as e:                       # most likely a typo in a tips file the player edited
        show_error(f"PathOfSpeed2 couldn't read its guide data (data folder):\n\n{e}\n\n"
                   "If you edited a tips file, check that change, or run tools/validate_guide.py.")
        return 1
    state = GameState()
    seen = SeenStore(STATE_DIR / "popups_seen.json")
    history = None if args.screenshot else HistoryStore(STATE_DIR / "history.json")
    ctl = Controller(guide, state, seen, settings, history)

    follower = LogFollower(log)
    for raw in follower.replay():   # rebuild current session state silently
        ctl.on_line(raw)
    if history is not None:
        state.merge_saved(history.load())   # earlier sessions, from before the replayed log
    ctl.apply_history_reset()
    ctl.save_history()
    ctl.live = True
    if state.current:
        ctl.tips_shown_at = datetime.now()
    ctl.render_all()
    follower.line.connect(ctl.on_line)
    follower.start()

    if not args.screenshot:
        tray = QSystemTrayIcon(tray_icon(), app)
        tray.setToolTip("PathOfSpeed2")
        menu = QMenu()
        for text, name in (("Settings", "settings"), ("Move panels", "move"),
                           ("Hide / show", "toggle"), ("Quit", "quit")):
            act = QAction(text, menu)
            act.triggered.connect(lambda _=False, n=name: ctl.on_hotkey(n))
            menu.addAction(act)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: ctl.open_settings()
                               if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        tray.show()
        ctl._tray, ctl._tray_menu = tray, menu   # keep references

    if not args.no_hooks and sys.platform == "win32" and not args.screenshot:
        from . import winapi
        hooks = winapi.Hooks(
            on_hotkey=ctl.hotkey.emit,
            on_scroll=ctl.scrolled.emit,
            hotkeys={0x54: "tips", 0x4D: "move", 0x4F: "toggle", 0x51: "quit", 0x53: "settings",
                     0x47: "grid"},  # T M O Q S G
            scroll_enabled=lambda: ctl.p["history"].isVisible() and (winapi.game_focused() or ctl.move_mode),
            # Only while the game (or one of the overlay's own windows) is in front:
            # in any other program Ctrl+Alt+letter goes to that program untouched.
            active=lambda: not ctl.dormant and (winapi.game_focused() or winapi.own_window_focused()),
        )
        hooks.install()
        app.aboutToQuit.connect(hooks.uninstall)
        topmost = QTimer(ctl, timeout=ctl.raise_all)
        topmost.start(3000)

    if sys.platform == "win32" and not args.screenshot:
        from . import winapi
        ctl.game_running = winapi.game_running

        def on_dormant(d: bool) -> None:
            follower.timer.setInterval(2000 if d else 200)   # barely any work while the game is closed
            if not args.screenshot:
                ctl._tray.setToolTip("PathOfSpeed2 - waiting for Path of Exile 2" if d else "PathOfSpeed2")
        ctl.dormant_changed.connect(on_dormant)
        ctl.check_game()                                    # start hidden if the game isn't open yet
        ctl.watch.start(2000)

    if not args.screenshot:
        ctl.start_update_check()

    ctl.update_visibility()
    if args.demo == "move":
        ctl.set_move_mode(True)
    elif args.demo == "popup":
        ctl.show_popup("Level 28: do the Trial of the Sekhemas for your 1st Ascendancy.")
    elif args.demo == "settings":
        ctl.open_settings()

    if args.screenshot:
        def snap() -> None:
            wins = [p for p in ctl.p.values() if p.isVisible()]
            for extra in (ctl.settings_window, ctl.move_panel):
                if extra and extra.isVisible():
                    wins.append(extra)
            box = QRect()
            for w in wins:
                box = box.united(w.frameGeometry())
            box.adjust(-10, -10, 10, 10)
            out = QPixmap(box.size())
            out.fill(QColor(40, 44, 52))      # stand-in for the game behind the overlay
            p = QPainter(out)
            for w in wins:
                p.drawPixmap(w.frameGeometry().topLeft() - box.topLeft(), w.grab())
            p.end()
            out.save(str(args.screenshot))
            print(f"saved {args.screenshot}")
            app.quit()
        QTimer.singleShot(int(args.after * 1000), snap)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
