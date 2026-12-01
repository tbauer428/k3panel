"""The P3 front panel (after the P3 Owner's Manual drawing) with a live spectrum/waterfall.

Keys: white legend above = TAP, yellow legend below = HOLD (as on the real P3).
The screen is drawn at device resolution; the rest of the panel scales with the window.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF

from ..kit import painting as pt
from ..kit.surface import Hot, Key, Knob, Surface
from . import dsp
from .panadapter import Panadapter

OX, OY = 205.0, 222.0
C = Qt.AlignmentFlag.AlignCenter
L = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter

NAVY = QColor("#001048")
TRACE = QColor("#ffff3c")
PEAK = QColor(200, 200, 60, 120)
CYAN = QColor("#30d8ff")
ORANGE = QColor("#ff9a2e")
MAGENTA = QColor("#ff40ff")


def R(x: float, y: float, w: float, h: float) -> QRectF:
    return QRectF(x - OX, y - OY, w, h)


def P(x: float, y: float) -> QPointF:
    return QPointF(x - OX, y - OY)


TFT = R(246, 254, 296, 176)
FN_KEY_X = [304, 355, 406, 457]


def fmt_freq(hz: float) -> str:
    hz = int(round(hz / 10)) * 10
    mhz, rem = divmod(hz, 1_000_000)
    return f"{mhz}.{rem // 1000:03d}.{(rem % 1000) // 10:02d}"


class P3FrontPanel(Surface):
    DESIGN_W = 423.0
    DESIGN_H = 290.0

    def __init__(self, pan: Panadapter, step: Callable[[], int]) -> None:
        super().__init__()
        self.pan = pan
        self.step = step
        self.setMinimumSize(560, 384)
        self._legends: list[tuple[QRectF, str, QColor]] = []
        self._build()
        pan.frame.connect(self.update)
        pan.changed.connect(self.update)

    def _key(self, x: float, y: float, w: float, tap: str, hold: str | None,
             on_tap: Callable[[], None], on_hold: Callable[[], None] | None, above: bool = True) -> None:
        rect = R(x, y, w, 14)
        self.elements.append(Key(rect, "", on_tap, on_hold, tip=tap + (f"  ·  hold: {hold}" if hold else ""),
                                 cap="pale"))
        self._legends.append((R(x - 10, y - 9.5, w + 20, 8), tap, pt.WHITE))
        if hold:
            self._legends.append((R(x - 10, y + 15.5, w + 20, 8), hold, pt.YELLOW))

    def _build(self) -> None:
        pan = self.pan
        x = 568
        self._key(x, 256, 29, "DISPLAY", "AVERAGE", lambda: pan.toggle("waterfall"), lambda: pan.select("avg"))
        self._key(x, 301, 29, "REF LVL", "SCALE", lambda: pan.select("ref"), lambda: pan.select("scale"))
        self._key(x, 346, 29, "SPAN", "CENTER", lambda: pan.select("span"), self._hold_center)
        self._key(x, 391, 29, "MKR A", "MKR B", lambda: pan.marker("A", False), lambda: pan.marker("B", True))
        self.elements.append(Knob(P(583, 469), 15, pan.turn, pan.tap_select, pan.hold_select, style="plain",
                                  ticks=40, tip="SELECT  ·  tap: QSY / menu select  ·  hold: undo QSY"))
        self._legends.append((R(563, 437, 40, 8), "SELECT", pt.WHITE))
        self._legends.append((R(558, 446, 50, 7), "TAP = QSY", pt.WHITE))
        y = 461
        self._key(251, y, 30, "POWER", None, lambda: pan.power(), None)
        for i, kx in enumerate(FN_KEY_X):
            n = i + 1
            self._key(kx, y, 30, f"FN{n}", f"FN{n + 4}", lambda n=n: pan.fn(n), lambda n=n: pan.fn(n + 4))
        self._key(508, y, 30, "MENU", "LABELS", lambda: pan.toggle("menu"), lambda: pan.toggle("labels"))
        self.elements.insert(0, Hot(TFT, on_wheel=self._wheel, on_click=self._click,
                                    tip="Click: tune VFO A · right-click: VFO B · wheel: tune VFO A"))

    def _hold_center(self) -> None:
        if self.pan.active == "center":
            self.pan.recenter()
        self.pan.select("center")

    def _frac(self, pos: QPointF) -> float:
        return (pos.x() - TFT.left()) / TFT.width()

    def _click(self, pos: QPointF, button: Qt.MouseButton) -> None:
        if self.pan.menu_open:
            return
        if pos.y() > self._fn_strip_top_design():
            return
        vfo = "b" if button == Qt.MouseButton.RightButton else "a"
        self.pan.click_tune(self._frac(pos), vfo, self.step())

    def _wheel(self, n: int, _pos: QPointF, shift: bool) -> None:
        if self.pan.menu_open or self.pan.active:
            self.pan.turn(n)
        else:
            self.pan.radio.tune_a(n * (10 if shift else 1), self.step())

    def _fn_strip_top_design(self) -> float:
        return TFT.bottom() - (TFT.height() * 0.1 if self.pan.labels else 0)

    # -- painting -------------------------------------------------------------------------
    def paint_background(self, p: QPainter) -> None:
        body = R(210, 227, 413, 273)
        g = QLinearGradient(body.topLeft(), body.bottomLeft())
        g.setColorAt(0, QColor("#1c1c1e"))
        g.setColorAt(1, QColor("#0f0f10"))
        p.setPen(QPen(QColor("#0b0b0c"), 1.2))
        p.setBrush(g)
        p.drawRoundedRect(body, 6, 6)
        p.setPen(QPen(QColor(255, 255, 255, 18), 0.8))
        p.drawLine(body.topLeft() + QPointF(6, 0.8), body.topRight() + QPointF(-6, 0.8))
        bez = R(235, 243, 318, 198)
        p.setPen(QPen(QColor("#45474b"), 0.8))
        p.setBrush(QColor("#0c0c0d"))
        p.drawRoundedRect(bez, 3, 3)
        for x, y in ((242, 250), (546, 250), (242, 434), (546, 434)):
            pt.screw(p, P(x, y), 3.0)
        for rect, s, col in self._legends:
            pt.text(p, rect, s, 4.4, col)
        pt.text(p, R(214, 484, 80, 10), "P3", 5.2, QColor("#9a9da2"), L)

    def paint_dynamic(self, p: QPainter) -> None:
        dev = self.xf().mapRect(TFT)
        p.save()
        p.resetTransform()
        p.setClipRect(dev)
        self._draw_screen(p, dev)
        p.restore()

    def _draw_screen(self, p: QPainter, T: QRectF) -> None:
        pan = self.pan
        pan.set_columns(int(T.width()))
        s = pan.radio.state
        p.fillRect(T, QColor("#000000"))
        fn_h = T.height() * 0.1 if pan.labels else 0.0
        hh = T.height() * 0.075
        body_h = T.height() - hh - fn_h
        spec_h = body_h * (1 - pan.wf_frac) if pan.waterfall else body_h
        spec = QRectF(T.left(), T.top() + hh, T.width(), spec_h)
        wfr = QRectF(T.left(), spec.bottom(), T.width(), body_h - spec_h)
        fpx = max(9.0, min(17.0, T.height() * 0.036))
        hh = max(hh, fpx * 1.5)
        body_h = T.height() - hh - fn_h
        spec_h = body_h * (1 - pan.wf_frac) if pan.waterfall else body_h
        spec = QRectF(T.left(), T.top() + hh, T.width(), spec_h)
        wfr = QRectF(T.left(), spec.bottom(), T.width(), body_h - spec_h)

        def label(r: QRectF, txt: str, col: QColor = pt.WHITE, align=C, scale: float = 1.0) -> None:
            f = pt.font(fpx * scale / 4, True, "DejaVu Sans Mono")
            p.setFont(f)
            p.setPen(col)
            p.drawText(r, align, txt)

        p.fillRect(QRectF(T.left(), T.top(), T.width(), hh + spec_h), NAVY)
        span_k = pan.span / 2000
        label(QRectF(T.left() + 4, T.top(), T.width() / 3, hh), f"-{span_k:.1f}", align=L)
        label(QRectF(T.right() - T.width() / 3 - 4, T.top(), T.width() / 3, hh), f"+{span_k:.1f}", align=RT)
        if pan.radio.connected:
            label(QRectF(T.left(), T.top(), T.width(), hh), fmt_freq(pan.center()))

        # grid + dB labels
        lo, rng = pan.ref_db, max(5.0, pan.scale_db)
        dot = QPen(QColor(255, 255, 255, 70), 1, Qt.PenStyle.DotLine)
        first = int(np.ceil(lo / 10) * 10)
        for db in range(first, int(lo + rng) + 1, 10):
            y = spec.bottom() - (db - lo) / rng * spec.height()
            if y < spec.top() + fpx * 0.6:
                continue
            p.setPen(dot)
            p.drawLine(QPointF(spec.left(), y), QPointF(spec.right(), y))
            label(QRectF(spec.left() + 3, y - fpx * 0.55, 60, fpx * 1.1), f"{db}", align=L, scale=0.85)
        p.setPen(QPen(QColor(255, 255, 255, 140), 1))
        for i in range(11):
            x = spec.left() + i * spec.width() / 10
            p.drawLine(QPointF(x, spec.top()), QPointF(x, spec.top() + (6 if i % 5 else 10)))

        def xof(rf: float) -> float:
            return spec.left() + pan.rf_to_x(rf) * spec.width()

        # VFO A passband + cursor, VFO B cursor
        if pan.radio.connected and s.get("vfo_a"):
            rx = dsp.rx_frequency(s)
            c = rx + dsp.passband_offset(s)
            bw = s.get("bw", 2700)
            band = QRectF(QPointF(xof(c - bw / 2), spec.top()), QPointF(xof(c + bw / 2), wfr.bottom()))
            p.fillRect(band.normalized(), QColor(48, 216, 255, 45))
            p.setPen(QPen(CYAN, 1))
            p.drawLine(QPointF(xof(rx), spec.top()), QPointF(xof(rx), spec.bottom()))
            vb = s.get("vfo_b")
            if vb and pan.rf_left <= vb <= pan.rf_right:
                pen = QPen(ORANGE if s.get("split") else QColor(255, 154, 46, 110), 1, Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawLine(QPointF(xof(vb), spec.top()), QPointF(xof(vb), spec.bottom()))

        # trace
        tr = pan.trace
        if tr is not None and len(tr) == pan.columns:
            ys = spec.bottom() - np.clip((tr - lo) / rng, -0.02, 1.0) * spec.height()
            xs = spec.left() + (np.arange(len(tr)) + 0.5) * spec.width() / len(tr)
            if pan.peak is not None and len(pan.peak) == len(tr):
                pys = spec.bottom() - np.clip((pan.peak - lo) / rng, -0.02, 1.0) * spec.height()
                p.setPen(QPen(PEAK, 1))
                p.drawPolyline(QPolygonF([QPointF(float(a), float(b)) for a, b in zip(xs, pys)]))
            p.setPen(QPen(TRACE, 1.2))
            p.drawPolyline(QPolygonF([QPointF(float(a), float(b)) for a, b in zip(xs, ys)]))

        # markers
        for k, col in (("A", CYAN), ("B", ORANGE)):
            m = pan.markers[k]
            if m is not None and pan.rf_left <= m <= pan.rf_right:
                x = xof(m)
                p.setPen(QPen(col, 1.5))
                p.drawLine(QPointF(x, spec.top() + hh * 0.2), QPointF(x, wfr.bottom()))
                label(QRectF(x + 3, spec.top() + 2, 30, fpx * 1.2), k, col, L)

        # waterfall
        if pan.waterfall and wfr.height() > 2:
            p.setPen(QPen(pt.WHITE, 1))
            p.drawLine(wfr.topLeft(), wfr.topRight())
            rows = min(int(wfr.height()), pan.wf.shape[0])
            wf = np.ascontiguousarray(pan.wf[:rows])
            img = QImage(wf.data, wf.shape[1], rows, wf.shape[1] * 4, QImage.Format.Format_RGB32)
            p.drawImage(QRectF(wfr.left(), wfr.top() + 1, wfr.width(), rows - 1), img,
                        QRectF(0, 0, wf.shape[1], rows - 1))

        # FN labels
        if fn_h:
            strip = QRectF(T.left(), T.bottom() - fn_h, T.width(), fn_h)
            p.fillRect(strip, QColor("#000000"))
            labels = pan.fn_labels()
            for i, kx in enumerate(FN_KEY_X):
                cx = self.xf().map(P(kx + 15, 0)).x()
                for row, idx in ((0, i), (1, i + 4)):
                    r = QRectF(cx - 45, strip.top() + row * fn_h / 2, 90, fn_h / 2)
                    label(r, labels[idx], pt.WHITE if row == 0 else MAGENTA, scale=0.9)

        # status / parameter text
        st = pan.status()
        center_msg = ""
        if not st["running"]:
            center_msg = "SDR off — tap POWER" if not pan.current_message() else ""
        elif not pan.radio.connected:
            center_msg = "No CAT data from the K3"
        if center_msg:
            label(QRectF(spec.left(), spec.center().y() - fpx, spec.width(), fpx * 2), center_msg, pt.WHITE)
        if st["overload"]:
            label(QRectF(T.right() - 60, T.top() + hh, 56, fpx * 1.3), "OVL", QColor("#ff3030"), RT)
        if pan.freeze:
            label(QRectF(T.right() - 120, T.top() + hh, 56, fpx * 1.3), "FRZ", QColor("#ffb030"), RT)
        param = pan.active_text()
        msg = pan.current_message()
        for i, (txt, col) in enumerate(((param, pt.WHITE), (msg, QColor("#ffe060")))):
            if txt:
                f = pt.font(fpx / 4, True, "DejaVu Sans Mono")
                p.setFont(f)
                w = p.fontMetrics().horizontalAdvance(txt) + 12
                r = QRectF(spec.left() + 40, spec.top() + 4 + i * fpx * 1.5, w, fpx * 1.35)
                p.fillRect(r, QColor(0, 0, 0, 170))
                label(r, txt, col)

        if pan.menu_open:
            self._draw_menu(p, spec.united(wfr), fpx, label)

    def _draw_menu(self, p: QPainter, area: QRectF, fpx: float, label) -> None:
        pan = self.pan
        rows = pan.menu
        row_h = fpx * 1.45
        box = QRectF(area.left() + area.width() * 0.12, area.top() + 6, area.width() * 0.76,
                     min(area.height() - 12, row_h * (len(rows) + 1.4)))
        p.fillRect(box, QColor(0, 10, 60, 235))
        p.setPen(QPen(pt.WHITE, 1))
        p.drawRect(box)
        label(QRectF(box.left(), box.top(), box.width(), row_h), "MENU", pt.YELLOW)
        visible = int((box.height() - row_h) // row_h)
        start = max(0, min(pan.menu_index - visible // 2, len(rows) - visible))
        for j, item in enumerate(rows[start:start + visible]):
            i = start + j
            r = QRectF(box.left() + 8, box.top() + row_h * (j + 1.1), box.width() - 16, row_h)
            sel = i == pan.menu_index
            if sel:
                p.fillRect(r, QColor(255, 255, 255, 230 if not pan.menu_edit else 60))
            col = QColor("#000000") if sel and not pan.menu_edit else pt.WHITE
            label(QRectF(r.left() + 4, r.top(), r.width() * 0.55, r.height()), item.name, col, L)
            vcol = QColor("#ffe060") if sel and pan.menu_edit else col
            label(QRectF(r.left() + r.width() * 0.5, r.top(), r.width() * 0.5 - 4, r.height()),
                  item.value(), vcol, RT)
