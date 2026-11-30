"""Move mode helpers.

- MoveBadge: painted on top of a box in move mode (dashed outline + the box's name). It is not
  part of the box's layout, so a box is exactly the same size moving as it is in play, and
  snapping boxes together in move mode gives the real result.
- MovePanel: a small window shown only in move mode, with the instructions and the grid
  controls. It is not one of the overlay boxes: it never snaps, joins or gets pushed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from .settings_ui import NoWheelCombo, NoWheelSpin

if TYPE_CHECKING:
    from .app import Controller

GOLD = QColor(224, 176, 80)

GRID_MODES = [("edges", "Box edges to lines"), ("center", "Box centre to lines"), ("off", "Off (box edges only)")]


class MoveBadge(QWidget):
    """Covers its box; draws an outline and the name. Ignores the mouse, takes no space."""

    def __init__(self, parent: QWidget, title: str) -> None:
        super().__init__(parent)
        self.title = title
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def follow(self) -> None:
        self.setGeometry(self.parentWidget().rect())
        self.raise_()

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(GOLD, 2, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
        f = QFont("Segoe UI", 6.5)
        f.setBold(True)
        p.setFont(f)
        text = self.title.upper()
        tw = p.fontMetrics().horizontalAdvance(text) + 10
        th = p.fontMetrics().height()
        r = QRectF(self.width() - tw - 10, 0, tw, th)          # chip on the top edge, like a tab
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 16, 10, 220))
        p.drawRoundedRect(r, 3, 3)
        p.setPen(GOLD)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


STYLE = """
QFrame#card { background: rgba(18, 15, 10, 235); border: 2px solid #e0b050; border-radius: 8px; }
QLabel { color: #e6e0d0; font-family: 'Segoe UI'; font-size: 9pt; background: transparent; }
QLabel#title { color: #f0d9a0; font-size: 11pt; font-weight: 700; }
QLabel#help { color: #c8bfae; }
QCheckBox { color: #e6e0d0; font-family: 'Segoe UI'; font-size: 9pt; }
QPushButton { background: #3a3122; color: #f0e6d0; border: 1px solid #806a40; border-radius: 4px;
              padding: 4px 10px; font-family: 'Segoe UI'; font-size: 9pt; }
QPushButton:hover { background: #4a3f2b; }
QPushButton#done { background: #6a5420; border-color: #e0b050; font-weight: 600; }
QSpinBox, QComboBox { background: #201b14; color: #e6e0d0; border: 1px solid #5a4a30; border-radius: 3px;
                      padding: 2px 4px; font-family: 'Segoe UI'; font-size: 9pt; }
"""


class MovePanel(QWidget):
    """Instructions and grid controls, shown only while moving boxes. Drag it by its title."""

    def __init__(self, ctl: "Controller") -> None:
        super().__init__()
        self.ctl, self.s = ctl, ctl.s
        self.setWindowTitle("PathOfSpeed2 - Move boxes")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setStyleSheet(STYLE)
        self._drag: QPoint | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(objectName="card")
        outer.addWidget(card)
        col = QVBoxLayout(card)
        col.setContentsMargins(12, 8, 12, 10)
        col.setSpacing(6)

        self.title = QLabel("Moving boxes", objectName="title")
        self.title.setCursor(Qt.CursorShape.SizeAllCursor)
        self.title.setToolTip("Drag here to move this panel")
        col.addWidget(self.title)
        help_ = QLabel("• Drag a box to place it anywhere.<br>"
                       "• Hold <b>Shift</b> while dragging to snap to the grid and other boxes.<br>"
                       "• <b>Ctrl</b>+drag moves every box joined to it.<br>"
                       "• <b>Ctrl+Alt+M</b> or <b>Done</b> locks the boxes in place.", objectName="help")
        help_.setTextFormat(Qt.TextFormat.RichText)
        help_.setWordWrap(True)
        col.addWidget(help_)

        form = QFormLayout()
        form.setHorizontalSpacing(10)
        self.grid_show = QCheckBox("Show grid  (Ctrl+Alt+G)")
        self.grid_show.toggled.connect(lambda v: self._set("grid_show", v))
        form.addRow(self.grid_show)
        self.grid_size = NoWheelSpin()
        self.grid_size.setRange(10, 400)
        self.grid_size.setSingleStep(5)
        self.grid_size.setSuffix(" px")
        self.grid_size.valueChanged.connect(lambda v: self._set("grid_size", v))
        form.addRow("Grid size", self.grid_size)
        self.grid_snap = NoWheelCombo()
        for value, text in GRID_MODES:
            self.grid_snap.addItem(text, value)
        self.grid_snap.currentIndexChanged.connect(lambda i: self._set("grid_snap", self.grid_snap.itemData(i)))
        form.addRow("Shift-snap to grid", self.grid_snap)
        self.gap = NoWheelSpin()
        self.gap.setRange(0, 40)
        self.gap.setSuffix(" px")
        self.gap.valueChanged.connect(lambda v: self._set("gap", v))
        form.addRow("Gap between boxes", self.gap)
        col.addLayout(form)

        row = QHBoxLayout()
        self.dock = QPushButton("Snap all back together")
        self.dock.clicked.connect(ctl.dock_all)
        self.done = QPushButton("Done", objectName="done")
        self.done.clicked.connect(lambda: ctl.set_move_mode(False))
        row.addWidget(self.dock)
        row.addStretch(1)
        row.addWidget(self.done)
        col.addLayout(row)
        self.setFixedWidth(300)

    def sync(self) -> None:
        """Show the current settings (they can also change from Settings or the hotkey)."""
        for w, value in ((self.grid_show, self.s["grid_show"]), (self.grid_size, self.s["grid_size"]),
                         (self.gap, self.s["gap"])):
            w.blockSignals(True)
            if isinstance(w, QCheckBox):
                w.setChecked(bool(value))
            else:
                w.setValue(int(value))
            w.blockSignals(False)
        self.grid_snap.blockSignals(True)
        self.grid_snap.setCurrentIndex([v for v, _ in GRID_MODES].index(self.s["grid_snap"]))
        self.grid_snap.blockSignals(False)

    def _set(self, key: str, value) -> None:
        self.s[key] = value
        self.s.save()
        self.ctl.settings_changed()

    def open(self) -> None:
        self.sync()
        self.adjustSize()
        pos = self.s["move_panel_pos"]
        if pos and QGuiApplication.screenAt(QPoint(pos[0] + 20, pos[1] + 10)):
            self.move(*pos)
        else:                                       # top centre of the screen the boxes are on
            scr = (QGuiApplication.screenAt(self.ctl.p["header"].geometry().center())
                   or QGuiApplication.primaryScreen()).availableGeometry()
            self.move(scr.x() + (scr.width() - self.width()) // 2, scr.y() + 60)
        self.show()
        self.raise_()

    # drag by the title
    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.title.geometry().contains(
                self.title.parentWidget().mapFrom(self, e.position().toPoint())):
            self._drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if self._drag is not None:
            self._drag = None
            self.s["move_panel_pos"] = [self.x(), self.y()]
            self.s.save()
