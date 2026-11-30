"""Settings window. Every change applies live and is saved straight away.

No scroll area, and no control reacts to the mouse wheel, so scrolling over the
window can never change a value by accident.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFormLayout, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QPushButton, QSlider, QSpinBox,
                               QTabWidget, QVBoxLayout, QWidget)

from .settings import KINDS, PANEL_TITLES, PANELS, Settings

STYLE = """
QWidget { background: #16161c; color: #e6e0d0; font-family: 'Segoe UI'; font-size: 10pt; }
QTabWidget::pane { border: 1px solid #4a4030; border-radius: 4px; }
QTabBar::tab { background: #24242c; padding: 6px 12px; border: 1px solid #4a4030; border-bottom: none; }
QTabBar::tab:selected { background: #33302a; color: #f0d9a0; }
QGroupBox { border: 1px solid #4a4030; border-radius: 6px; margin-top: 14px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; color: #f0d9a0; font-weight: 600; }
QSpinBox, QPushButton, QComboBox { background: #24242c; border: 1px solid #4a4030; border-radius: 4px; padding: 3px 8px; }
QPushButton:hover { background: #33302a; }
"""


class NoWheelSpin(QSpinBox):
    def wheelEvent(self, e) -> None:  # noqa: N802
        e.ignore()


class NoWheelSlider(QSlider):
    def wheelEvent(self, e) -> None:  # noqa: N802
        e.ignore()


class NoWheelCombo(QComboBox):
    def wheelEvent(self, e) -> None:  # noqa: N802
        e.ignore()


def hint(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setStyleSheet("color: #8a8a8a;")
    return lab


class SettingsWindow(QWidget):
    def __init__(self, settings: Settings, on_change: Callable[[], None],
                 actions: dict[str, Callable[[], None]], update: tuple[str, str] | None = None) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.s, self.on_change = settings, on_change
        self.setWindowTitle("PathOfSpeed2 - Settings")
        self.setStyleSheet(STYLE)

        tabs = QTabWidget()
        tabs.addTab(self._general(actions), "General")
        if update:
            self.show_update(*update)
        short = {"header": "Timer", "tips": "Tips", "history": "History", "level": "Clear/Skip", "popup": "Popups"}
        for p in PANELS:
            tabs.addTab(self._box_tab(p, actions), short[p])
        tabs.addTab(self._layout_tab(actions), "Layout && grid")
        tabs.setUsesScrollButtons(False)
        self.tabs = tabs

        outer = QVBoxLayout(self)
        outer.addWidget(tabs)
        outer.addWidget(hint("Hotkeys: Ctrl+Alt+S settings · M move · G grid · T tips · O hide · Q quit · "
                             "Alt+wheel history"))
        self.adjustSize()

    # --- tabs -----------------------------------------------------------------
    def _general(self, actions) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        g = QGroupBox("Whole overlay")
        f = QFormLayout(g)
        f.addRow("Text size %", self._spin(["font_scale"], 60, 250, 5))
        f.addRow("Overall opacity %", self._spin(["opacity"], 20, 100, 5))
        f.addRow(self._check("Hide while Path of Exile 2 isn't running (wakes up when it starts)",
                             ["hide_without_game"]))
        col.addWidget(g)
        g = QGroupBox("Clear or skip")
        f = QFormLayout(g)
        f.addRow("Widen XP range by (levels)", self._spin(["xp_band_extra"], -3, 5, 1))
        f.addRow(hint("Full XP within 3 + level/16 of the area level. Outside that range the box says SKIP."))
        col.addWidget(g)
        g = QGroupBox("About")
        f = QFormLayout(g)
        from . import __version__
        about = QLabel(
            f"<b>PathOfSpeed2 v{__version__}</b>: unofficial, reads only the game's log file.<br>"
            "Guide data adapted from the <a href='https://github.com/domistae/poe2-leveling' style='color:#9fd3ff'>"
            "PoE2 Leveling Guide by domistae</a> and the "
            "<a href='https://github.com/Lailloken/Exile-UI' style='color:#9fd3ff'>Exile-UI act tracker by "
            "Lailloken</a> (both MIT). Not affiliated with or endorsed by them or Grinding Gear Games.")
        about.setWordWrap(True)
        about.setOpenExternalLinks(True)
        about.setStyleSheet("color: #8a8a8a;")
        f.addRow(about)
        f.addRow(self._check("Check GitHub for a newer version at startup", ["check_updates"]))
        col.addWidget(g)
        col.addStretch(1)
        self.update_bar = QLabel()
        self.update_bar.setWordWrap(True)
        self.update_bar.setOpenExternalLinks(True)
        self.update_bar.setStyleSheet("background: rgba(224, 176, 80, 0.15); color: #ffd36b; "
                                      "border: 1px solid #e0b050; border-radius: 4px; padding: 6px 10px;")
        self.update_bar.hide()
        col.addWidget(self.update_bar)
        return w

    def _box_tab(self, name: str, actions) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        g = QGroupBox(f"{PANEL_TITLES[name]} box")
        f = QFormLayout(g)
        f.addRow(self._check("Show this box", ["boxes", name, "show"]))
        f.addRow("Width (px)", self._spin(["boxes", name, "width"], 160, 1200, 10))
        f.addRow("Text size % (on top of global)", self._spin(["boxes", name, "font"], 50, 300, 5))
        f.addRow("Background colour", self._colour(["boxes", name, "bg"]))
        f.addRow("Background opacity", self._slider(["boxes", name, "bg_alpha"], 0, 255))
        f.addRow(self._check("Border", ["boxes", name, "border"]))
        col.addWidget(g)

        if name == "tips":
            g = QGroupBox("Tips")
            f = QFormLayout(g)
            f.addRow(self._check("Auto-collapse tips (off = tips always stay open)", ["tips_auto_collapse"]))
            f.addRow("Collapse after (s)", self._spin(["tips_collapse_seconds"], 5, 600, 5))
            f.addRow(self._check("Show source markers: (1 src) / (disputed) / (yours)", ["show_conf"]))
            kinds = QGridLayout()
            for i, k in enumerate(KINDS):
                kinds.addWidget(self._check(k.upper(), ["tip_kinds", k]), i // 4, i % 4)
            f.addRow("Tip types shown", kinds)
            col.addWidget(g)
        elif name == "history":
            g = QGroupBox("History")
            f = QFormLayout(g)
            f.addRow("Rows", self._spin(["history_rows"], 3, 40, 1))
            f.addRow(self._check("Invert Alt+scroll (wheel up = older)", ["invert_scroll"]))
            b = QPushButton("Reset zone history (keeps the current zone, timer restarts)")
            b.clicked.connect(actions["reset_history"])
            f.addRow(b)
            col.addWidget(g)
        elif name == "popup":
            g = QGroupBox("Popups")
            f = QFormLayout(g)
            f.addRow("Show for (s)", self._spin(["popup_seconds"], 3, 120, 1))
            b = QPushButton("Show once-only popups again")
            b.clicked.connect(actions["reset_popups"])
            f.addRow(b)
            col.addWidget(g)
        col.addStretch(1)
        return w

    def _layout_tab(self, actions) -> QWidget:
        w = QWidget()
        col = QVBoxLayout(w)
        g = QGroupBox("Moving boxes")
        f = QFormLayout(g)
        f.addRow(hint("Ctrl+Alt+M (or the button) turns move mode on. Drag a box to place it freely. "
                      "Hold Shift while dragging to snap it to the grid and to other boxes' edges. "
                      "Ctrl+drag moves every box joined to it."))
        f.addRow("Box snap distance (px)", self._spin(["snap_distance"], 0, 60, 2))
        f.addRow("Gap between joined boxes (px)", self._spin(["gap"], 0, 40, 1))
        row = QHBoxLayout()
        for text, key in (("Move boxes", "move"), ("Snap all back together", "dock")):
            b = QPushButton(text)
            b.clicked.connect(actions[key])
            row.addWidget(b)
        f.addRow(row)
        col.addWidget(g)

        g = QGroupBox("Grid")
        f = QFormLayout(g)
        f.addRow(self._check("Show grid in move mode (Ctrl+Alt+G)", ["grid_show"]))
        f.addRow("Grid size (px)", self._spin(["grid_size"], 10, 400, 5))
        modes = NoWheelCombo()
        options = [("edges", "Box edges to lines"), ("center", "Box centre to lines"), ("off", "Off (box edges only)")]
        for value, text in options:
            modes.addItem(text, value)
        modes.setCurrentIndex([v for v, _ in options].index(self.s["grid_snap"]))
        modes.currentIndexChanged.connect(lambda i: self._set(["grid_snap"], modes.itemData(i)))
        self.grid_mode = modes
        f.addRow("Shift-snap to grid", modes)
        col.addWidget(g)
        col.addStretch(1)
        return w

    # --- bound controls -------------------------------------------------------
    def _get(self, path: list[str]):
        v = self.s.data
        for k in path:
            v = v[k]
        return v

    def _set(self, path: list[str], value) -> None:
        d = self.s.data
        for k in path[:-1]:
            d = d[k]
        d[path[-1]] = value
        self.s.save()
        self.on_change()

    def _spin(self, path, lo, hi, step) -> QSpinBox:
        w = NoWheelSpin()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        w.setValue(int(self._get(path)))
        w.valueChanged.connect(lambda v: self._set(path, v))
        return w

    def _slider(self, path, lo, hi) -> QSlider:
        w = NoWheelSlider(Qt.Orientation.Horizontal)
        w.setRange(lo, hi)
        w.setValue(int(self._get(path)))
        w.valueChanged.connect(lambda v: self._set(path, v))
        return w

    def _check(self, text, path) -> QCheckBox:
        w = QCheckBox(text)
        w.setChecked(bool(self._get(path)))
        w.toggled.connect(lambda v: self._set(path, v))
        return w

    def _colour(self, path) -> QPushButton:
        b = QPushButton()

        def paint() -> None:
            c = self._get(path)
            b.setText(c)
            b.setStyleSheet(f"background: {c}; color: {'#000' if QColor(c).lightness() > 128 else '#fff'};")

        def pick() -> None:
            c = QColorDialog.getColor(QColor(self._get(path)), self, "Background colour")
            if c.isValid():
                self._set(path, c.name())
                paint()

        paint()
        b.clicked.connect(pick)
        return b

    def show_update(self, tag: str, url: str) -> None:
        import html
        from . import __version__
        self.update_bar.setText(
            f"Update available: <b>{html.escape(tag)}</b> (you have v{__version__}). "
            f"<a href='{html.escape(url, quote=True)}' style='color:#9fd3ff'>Download it on GitHub ↗</a>")
        self.update_bar.show()

    def open(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
