"""A scalable, fully painted control surface with keys, knobs and hot regions.

Subclasses lay out elements in fixed design coordinates; the surface scales to fit
the widget while keeping its aspect ratio, and handles tap/hold and knob gestures.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPixmap, QTransform, QWheelEvent
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import painting as pt

HOLD_MS = 550

Cb = Callable[[], None] | None


@dataclass(eq=False)
class Key:
    rect: QRectF
    label: str
    on_tap: Cb = None
    on_hold: Cb = None
    sub: str = ""            # small second line on the cap (keypad digit)
    round_key: bool = False
    label_px: float = 5.2
    tip: str = ""
    pressed: bool = False
    cap: str = "dark"        # see painting.CAPS
    corners: str = "all"     # 'all' | 'left' | 'right' | 'none' (rocker segments)
    bold: bool | None = None
    quad: tuple[QPointF, float, float, int] | None = None   # round-pad segment: centre, r_in, r_out, quadrant
    latched: Callable[[], bool] | None = None   # drawn held down while this returns True

    def contains(self, pt_: QPointF) -> bool:
        if self.quad:
            c, r_in, r_out, q = self.quad
            d = pt_ - c
            dist = math.hypot(d.x(), d.y())
            want = {0: (d.x() < 0 and d.y() < 0), 1: (d.x() >= 0 and d.y() < 0),
                    2: (d.x() < 0 and d.y() >= 0), 3: (d.x() >= 0 and d.y() >= 0)}[q]
            return r_in <= dist <= r_out and want
        return self.rect.adjusted(-1, -1, 1, 1).contains(pt_)

    def paint(self, p: QPainter) -> None:
        if self.quad:
            c, r_in, r_out, q = self.quad
            pt.quad_key(p, c, r_in, r_out, q, self.label, self.pressed, self.label_px)
        else:
            down = self.pressed or bool(self.latched and self.latched())
            pt.key(p, self.rect, self.label, self.sub, down, self.round_key, self.label_px, self.cap,
                   self.corners, self.bold)


@dataclass(eq=False)
class Knob:
    center: QPointF
    radius: float
    on_turn: Callable[[int], None] | None = None
    on_tap: Cb = None
    on_hold: Cb = None
    style: str = "small"                       # 'vfo' | 'small' | 'dual'
    ticks: int = 60                            # detents per revolution when dragging
    on_turn_outer: Callable[[int], None] | None = None  # outer ring of a 'dual' knob
    tip: str = ""
    angle: float = -90.0
    angle_outer: float = 125.0
    # pots: live value 0..1 for the pointer, swept from `stop` degrees clockwise through `travel`
    value: Callable[[], float | None] | None = None
    value_outer: Callable[[], float | None] | None = None
    stop: float = 135.0          # screen degrees (y down): 135 = bottom-left
    travel: float = 270.0
    _acc: float = 0.0

    def contains(self, pt_: QPointF) -> bool:
        d = pt_ - self.center
        return math.hypot(d.x(), d.y()) <= self.radius * 1.05

    def is_outer(self, pt_: QPointF) -> bool:
        d = pt_ - self.center
        return self.style == "dual" and math.hypot(d.x(), d.y()) > self.radius * 0.66

    def rotate(self, degrees: float, outer: bool = False) -> None:
        if outer and self.on_turn_outer:
            self.angle_outer = (self.angle_outer + degrees) % 360
        else:
            self.angle = (self.angle + degrees) % 360
        self._acc += degrees * self.ticks / 360
        steps = int(self._acc)
        if steps:
            self._acc -= steps
            fn = self.on_turn_outer if outer and self.on_turn_outer else self.on_turn
            if fn:
                fn(steps)

    def paint(self, p: QPainter) -> None:
        angle, outer = self.angle, self.angle_outer
        if self.value is not None:
            v = self.value()
            angle = self.stop + self.travel * (0.0 if v is None else max(0.0, min(1.0, v)))
        if self.value_outer is not None:
            v = self.value_outer()
            outer = self.stop + self.travel * (0.0 if v is None else max(0.0, min(1.0, v)))
        pt.knob(p, self.center, self.radius, angle, self.style, outer)


@dataclass(eq=False)
class Hot:
    """A region with custom wheel/click behaviour (e.g. a VFO on the LCD)."""
    rect: QRectF
    on_wheel: Callable[[int, QPointF, bool], None] | None = None   # steps, pos, shift
    on_click: Callable[[QPointF, Qt.MouseButton], None] | None = None
    on_double: Callable[[QPointF], None] | None = None
    tip: str = ""

    def contains(self, pt_: QPointF) -> bool:
        return self.rect.contains(pt_)


Element = Key | Knob | Hot


class Surface(QWidget):
    DESIGN_W = 100.0
    BACKDROP = QColor("#6c7077")
    DESIGN_H = 50.0

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.elements: list[Element] = []
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(int(self.DESIGN_W * 0.9), int(self.DESIGN_H * 0.9))
        self._active: Element | None = None
        self._press_pos: QPointF | None = None
        self._last_pos: QPointF | None = None
        self._moved = False
        self._held = False
        self._outer = False
        self._hold_timer = QTimer(self, singleShot=True, interval=HOLD_MS, timeout=self._on_hold_timer)
        self._bg: QPixmap | None = None
        self._wheel_acc = 0.0

    # -- to override -----------------------------------------------------------
    def paint_background(self, p: QPainter) -> None:
        """Static artwork (panel, silkscreen); cached until resize."""

    def paint_dynamic(self, p: QPainter) -> None:
        """Displays, LEDs, anything that changes; drawn under the keys/knobs."""

    # -- geometry ----------------------------------------------------------------
    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, w: int) -> int:
        return int(w * self.DESIGN_H / self.DESIGN_W)

    def xf(self) -> QTransform:
        sc = min(self.width() / self.DESIGN_W, self.height() / self.DESIGN_H)
        ox = (self.width() - self.DESIGN_W * sc) / 2
        oy = (self.height() - self.DESIGN_H * sc) / 2
        return QTransform(sc, 0, 0, sc, ox, oy)

    def to_design(self, pos: QPointF) -> QPointF:
        inv, _ = self.xf().inverted()
        return inv.map(pos)

    def resizeEvent(self, e) -> None:
        self._bg = None
        super().resizeEvent(e)

    def invalidate_background(self) -> None:
        self._bg = None
        self.update()

    # -- painting ------------------------------------------------------------------
    def paintEvent(self, _e) -> None:
        dpr = self.devicePixelRatioF()
        if self._bg is None or self._bg.size() != self.size() * dpr:
            pm = QPixmap(self.size() * dpr)
            pm.setDevicePixelRatio(dpr)
            pm.fill(self.BACKDROP)
            bp = QPainter(pm)
            bp.setRenderHint(QPainter.RenderHint.Antialiasing)
            bp.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            bp.setTransform(self.xf())
            self.paint_background(bp)
            bp.end()
            self._bg = pm
        p = QPainter(self)
        p.drawPixmap(0, 0, self._bg)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setTransform(self.xf())
        self.paint_dynamic(p)
        for el in self.elements:
            if isinstance(el, (Key, Knob)):
                el.paint(p)

    # -- interaction ------------------------------------------------------------------
    def _hit(self, pos: QPointF) -> Element | None:
        for el in reversed(self.elements):
            if el.contains(pos):
                return el
        return None

    def mousePressEvent(self, e: QMouseEvent) -> None:
        pos = self.to_design(e.position())
        el = self._hit(pos)
        if el is None:
            return
        if isinstance(el, Hot):
            if el.on_click:
                el.on_click(pos, e.button())
            return
        if e.button() == Qt.MouseButton.RightButton:
            if el.on_hold:
                el.on_hold()
            return
        self._active, self._press_pos, self._last_pos = el, pos, pos
        self._moved = self._held = False
        if isinstance(el, Knob):
            self._outer = el.is_outer(pos)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        if isinstance(el, Key):
            el.pressed = True
            self.update()
        if getattr(el, "on_hold", None):
            self._hold_timer.start()

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        pos = self.to_design(e.position())
        el = self._active
        if isinstance(el, Knob) and self._last_pos is not None:
            c = el.center
            p0, p1 = self._last_pos - c, pos - c
            if math.hypot(p1.x(), p1.y()) > el.radius * 0.1:
                a0 = math.degrees(math.atan2(p0.y(), p0.x()))
                a1 = math.degrees(math.atan2(p1.y(), p1.x()))
                d = (a1 - a0 + 180) % 360 - 180
                if abs(d) > 0.2 or self._moved:
                    if not self._moved and abs(d) > 0.2:
                        self._moved = True
                        self._hold_timer.stop()
                    el.rotate(d, self._outer)
                    self.update()
            self._last_pos = pos
            return
        if self._active is None:
            hit = self._hit(pos)
            self.setCursor(Qt.CursorShape.PointingHandCursor if isinstance(hit, (Key, Knob))
                           else Qt.CursorShape.ArrowCursor)
            tip = getattr(hit, "tip", "") if hit else ""
            if tip:
                QToolTip.showText(e.globalPosition().toPoint(), tip, self)
            else:
                QToolTip.hideText()

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        el = self._active
        self._active = None
        self._hold_timer.stop()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if el is None:
            return
        if isinstance(el, Key):
            el.pressed = False
            self.update()
        if not self._moved and not self._held and getattr(el, "on_tap", None):
            el.on_tap()

    def _on_hold_timer(self) -> None:
        el = self._active
        if el is not None and not self._moved and getattr(el, "on_hold", None):
            self._held = True
            el.on_hold()

    def mouseDoubleClickEvent(self, e: QMouseEvent) -> None:
        pos = self.to_design(e.position())
        el = self._hit(pos)
        if isinstance(el, Hot) and el.on_double:
            el.on_double(pos)
        else:
            self.mousePressEvent(e)

    def wheelEvent(self, e: QWheelEvent) -> None:
        pos = self.to_design(e.position())
        el = self._hit(pos)
        self._wheel_acc += (e.angleDelta().y() or e.angleDelta().x()) / 120
        steps = int(self._wheel_acc)
        self._wheel_acc -= steps
        shift = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if steps and isinstance(el, Knob):
            el.rotate(steps * (10 if shift else 1) * 360 / el.ticks, el.is_outer(pos))
            self.update()
        elif steps and isinstance(el, Hot) and el.on_wheel:
            el.on_wheel(steps, pos, shift)
        e.accept()
