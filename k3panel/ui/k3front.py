"""The K3 front panel, laid out to match the proportions of the real K3 front panel.

Coordinates are in a 1400 px-wide reference layout; R()/P() map them to design units.
White legends are TAP functions, yellow legends below a key are HOLD functions.
"""
from __future__ import annotations

import math
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from ..kit import painting as pt
from ..kit.surface import Hot, Key, Knob, Surface
from ..radio import Radio
from .lcd import H as LCD_H, W as LCD_W, LcdRenderer, VFO_A_RECT, VFO_B_RECT

K = 0.5236                 # artwork px -> design units
MX, MY = 6.0, 5.0          # margin for the drop shadow
GREEN = QColor("#38e04a")
RED = QColor("#ff2a1f")
AMBER = QColor("#e6a21a")
YELLOW_LED = QColor("#fbf32a")
LINE = QColor("#8a8a8a")   # VFO / MESSAGE brackets
C = Qt.AlignmentFlag.AlignCenter
L = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RA = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter

LBL = 7.4                  # key legend px (design units)
HOLD = 7.2                 # yellow hold legend px
SILK = 7.0                 # other white silkscreen


def R(x: float, y: float, w: float, h: float) -> QRectF:
    return QRectF(MX + x * K, MY + y * K, w * K, h * K)


def P(x: float, y: float) -> QPointF:
    return QPointF(MX + x * K, MY + y * K)


def S(v: float) -> float:
    return v * K


LCD_RECT = R(339, 49, 623, 146)
KEYPAD_X = (1011, 1088, 1163)
KEYPAD_Y = (15, 92, 169, 247)
MF_KNOBS = {"shift": (379, 306), "width": (520, 306), "spd": (379, 450), "pwr": (520, 450)}


class K3FrontPanel(Surface):
    DESIGN_W = 1400 * K + 2 * MX
    DESIGN_H = 515 * K + 2 * MY

    def __init__(self, radio: Radio, step: Callable[[], int],
                 on_power: Callable[[], None], on_freq_entry: Callable[[str], None]) -> None:
        super().__init__()
        self.radio = radio
        self.step = step
        self.lcd = LcdRenderer()
        self.setMinimumSize(745, 282)
        # local view of the multifunction knob selections (the K3 can't report them)
        self.fn = {"shift": "shift", "width": "width", "spd": None, "pwr": "pwr"}
        self._legends: list[tuple[QRectF, str, float, QColor, Qt.AlignmentFlag]] = []
        self._build(on_power, on_freq_entry)
        radio.updated.connect(lambda _u: self.update())
        radio.connectionChanged.connect(self._on_link)

    # -- layout -----------------------------------------------------------------------
    def _legend(self, x: float, y: float, s: str, color: QColor = pt.YELLOW, px: float = HOLD,
                align: Qt.AlignmentFlag = C, w: float = 120) -> None:
        """Legend centred (or left/right aligned) on artwork point (x, y)."""
        if align == C:
            rect = R(x - w / 2, y - 12, w, 24)
        elif align == L:
            rect = R(x, y - 12, w, 24)
        else:
            rect = R(x - w, y - 12, w, 24)
        self._legends.append((rect, s, px, color, align))

    # -- REV latch ----------------------------------------------------------------
    _rev_on = False

    def _rev_swap(self) -> bool:
        r = self.radio
        fa, fb = r.state.get("vfo_a"), r.state.get("vfo_b")
        if not r.connected or fa is None or fb is None:
            return False
        r.set("vfo_a", fb, coalesce=False)
        r.set("vfo_b", fa, coalesce=False)
        return True

    def _rev_hold(self) -> None:
        if not self._rev_on and self._rev_swap():
            self._rev_on = True
            self.update()

    def _rev_tap(self) -> None:
        if self._rev_on:
            self._rev_swap()
            self._rev_on = False
            self.update()

    def _on_link(self, up: bool, _msg: str = "") -> None:
        if not up:
            self._rev_on = False     # link gone: nothing left to undo from here
        self.update()

    def release_rev(self) -> None:
        """Undo a latched REV (call before disconnecting)."""
        self._rev_tap()

    def _key(self, x: float, y: float, w: float, h: float, label: str, code: int | None,
             hold: str | None = None, sub: str = "", tap: Callable[[], None] | None = None,
             px: float = LBL, cap: str = "dark", hold_y: float | None = None, bold: bool | None = None,
             tip: str = "", show_hold: bool = True) -> Key:
        r = self.radio
        on_tap = tap or ((lambda c=code: r.tap(c)) if code is not None else None)
        on_hold = (lambda c=code: r.hold(c)) if (code is not None and hold) else None
        k = Key(R(x, y, w, h), label, on_tap, on_hold, sub, False, px,
                tip or (f"{label.replace(chr(10), ' ')}" + (f"  ·  hold: {hold}" if hold else "")),
                cap=cap, bold=bold)
        self.elements.append(k)
        if hold and show_hold:
            self._legend(x + w / 2, hold_y if hold_y is not None else y + h + 15, hold)
        return k

    def _rocker(self, x: float, y: float, name: str, left: tuple[int, str], right: tuple[int, str],
                hold_y: float) -> None:
        """BAND / MODE rocker: one cap with ∨ and ∧ ends (the middle carries the name only)."""
        w, h, end = 109, 34, 27
        self._key(x, y, end, h, "∨", left[0], left[1], px=9, cap="mid", show_hold=False,
                  tip=f"{name} down  ·  hold: {left[1]}").corners = "left"
        self.elements.append(Key(R(x + end, y, w - 2 * end, h), name, label_px=LBL, cap="mid",
                                 corners="none", tip=name, bold=True))
        self._key(x + w - end, y, end, h, "∧", right[0], right[1], px=9, cap="mid", show_hold=False,
                  tip=f"{name} up  ·  hold: {right[1]}").corners = "right"
        self._legend(x, hold_y, left[1], align=L)
        self._legend(x + w, hold_y, right[1], align=RA)

    def _build(self, on_power, on_freq_entry) -> None:
        r = self.radio
        # left block
        self._rocker(24, 15, "BAND", (9, "VOX"), (10, "QSK"), 65)
        self._key(162, 14, 56, 36, "MENU", 14, "CONFIG", hold_y=65)
        self._key(237, 14, 56, 36, "DISP", 8, "METER", hold_y=65)
        self._rocker(24, 92, "MODE", (17, "ALT"), (18, "TEST"), 143)
        self._key(162, 90, 56, 36, "XMIT", 16, "TUNE", hold_y=143,
                  tip="XMIT (transmits!)  ·  hold: TUNE (transmits!)")
        self._key(237, 90, 56, 36, "ATU\nTUNE", 19, "ATU", hold_y=143, px=6.8,
                  tip="ATU TUNE (transmits!)  ·  hold: ATU")
        self._key(24, 168, 109, 37, "POWER", None, tap=on_power, cap="mid", bold=False, px=9.0,
                  tip="Connect / disconnect this panel (the radio itself is not switched)")
        self._key(162, 168, 56, 37, "RX\nANT", 25, px=6.8)
        self._key(237, 168, 56, 37, "ANT", 26, "ANT NAME", show_hold=False)

        # gain pots (concentric: inner = main, outer ring = sub)
        def frac(field: str, top: int) -> Callable[[], float | None]:
            return lambda: (r.state[field] / top) if r.connected and field in r.state else None

        # pots with hard stops at the two bottom dots (min bottom-left, max bottom-right)
        self.elements.append(Knob(P(228, 307), S(49), lambda n: r.nudge("af", n * 3), style="dual",
                                  on_turn_outer=lambda n: r.nudge("af_b", n * 3), ticks=60,
                                  value=frac("af", 255), value_outer=frac("af_b", 255),
                                  tip="AF gain (outer ring: SUB AF)"))
        def has_sub() -> bool:
            return "S" in r.state.get("options", ())

        def rf_outer(n: int) -> None:
            if has_sub():
                r.nudge("rf_b", n * 3)
            else:
                r.nudge("squelch", n)

        def rf_outer_value() -> float | None:
            return frac("rf_b", 250)() if has_sub() else frac("squelch", 29)()

        self.elements.append(Knob(P(228, 451), S(49), lambda n: r.nudge("rf", n * 3), style="dual",
                                  on_turn_outer=rf_outer, ticks=60,
                                  value=frac("rf", 250), value_outer=rf_outer_value,
                                  tip="RF gain (outer ring: SUB RF gain, or squelch without a sub receiver)"))

        # multifunction encoders
        turns = {"shift": (self._turn_shift, self._tap_shift, 58, "SHIFT / LO CUT", "NORM"),
                 "width": (self._turn_width, self._tap_width, 59, "HI CUT / WIDTH", "I/II"),
                 "spd": (self._turn_spd, self._tap_spd, 57, "SPEED / MIC", "DELAY"),
                 "pwr": (self._turn_pwr, self._tap_pwr, 56, "CMP / PWR", "MON")}
        for name, (x, y) in MF_KNOBS.items():
            turn, tap, code, label, hold = turns[name]
            self.elements.append(Knob(P(x, y), S(34), turn, tap, (lambda c=code: r.hold(c)),
                                      tip=f"{label}  ·  tap: select  ·  hold: {hold}"))

        # VFO A + its keys
        self.elements.append(Knob(P(762, 367), S(126), lambda n: r.tune_a(n, self.step()), style="vfo",
                                  ticks=100, tip="VFO A"))
        self._key(918, 248, 56, 35, "FREQ\nENT", 41, "SCAN", cap="amber", px=6.8, hold_y=298)
        self._key(918, 324, 56, 31, "FINE", 49, "COARSE", hold_y=368)
        self._key(918, 391, 56, 31, "RATE", 50, "LOCK", hold_y=436)
        self._key(918, 460, 56, 31, "SUB", 48, "DVRSTY", bold=True, show_hold=False)

        # keypad
        pad = [
            [(11, "A / B", "1", "B SET"), (12, "REV", "2", None), (13, "A ► B", "3", "SPLIT")],
            [(24, "PRE", "4", "ATT"), (27, "AGC", "5", "OFF"), (29, "XFIL", "6", "DUAL PB")],
            [(33, "NB", "7", "LEVEL"), (34, "NR", "8", "ADJ"), (32, "NTCH", "9", "MAN")],
            [(42, "SPOT", "▪", "PITCH"), (40, "CWT", "0", "TEXT DEC"), (43, "AFX", "◂┘", "DATA MD")],
        ]
        hold_rows = (63, 143, 220, 298)
        for row, y, hy in zip(pad, KEYPAD_Y, hold_rows):
            for (code, label, digit, hold), x in zip(row, KEYPAD_X):
                if code in (11, 13):     # B SET / SPLIT sit at the ends of the VFO bracket
                    self._key(x, y, 55, 35, label, code, hold, sub=digit, px=7.2, show_hold=False)
                elif code == 12:         # REV: the radio's REV only lasts while the real key is held, and
                    # CAT can't hold it, so the panel latches it by swapping VFO A and B (tap to undo)
                    k = self._key(x, y, 55, 35, label, None, None, sub=digit, px=7.2, tap=self._rev_tap,
                                  tip="REV  ·  hold: latch A/B reversed (swaps VFO A and B)  ·  tap: release")
                    k.on_hold = self._rev_hold
                    k.latched = lambda: self._rev_on
                else:
                    self._key(x, y, 55, 35, label, code, hold, sub=digit, px=7.2, hold_y=hy)
        self._legend(1016, 63, "B SET", align=L)
        self._legend(1213, 63, "SPLIT", align=RA)
        self._legend(1114, 77, "VFO", pt.WHITE, SILK)
        self.elements.append(Knob(P(1113, 415), S(76), lambda n: r.tune_b(n, self.step()), style="plain",
                                  ticks=60, tip="VFO B"))

        # memories / messages
        self._key(1250, 14, 54, 35, "V►M", 15, "AF REC", cap="mid", hold_y=63)
        self._key(1326, 14, 54, 35, "M►V", 23, "AF PLAY", cap="mid", hold_y=63)
        pad_c = P(1316, 147)
        for code, label, hold, q in ((21, "M1", "M1 RPT", 0), (31, "M2", "M2 RPT", 1),
                                     (35, "M3", "M3 RPT", 2), (39, "M4", "M4 RPT", 3)):
            self.elements.append(Key(QRectF(pad_c.x() - S(69), pad_c.y() - S(69), S(138), S(138)), label,
                                     (lambda c=code: r.tap(c)), (lambda c=code: r.hold(c)), label_px=LBL,
                                     tip=f"{label}  ·  hold: {hold}", quad=(pad_c, S(31), S(69), q)))
        self.elements.append(Key(QRectF(pad_c.x() - S(23), pad_c.y() - S(23), S(46), S(46)), "REC",
                                 lambda: r.tap(37), lambda: r.hold(37), round_key=True, label_px=LBL,
                                 cap="mid", tip="REC  ·  hold: MSG BANK"))
        self._legend(1315, 230, "MESSAGE", pt.WHITE, SILK)

        # RIT / XIT
        self._key(1250, 248, 54, 35, "RIT", 45, "PF1", cap="mid", hold_y=298)
        self._key(1326, 248, 54, 35, "XIT", 47, "PF2", cap="mid", hold_y=298)
        self._key(1287, 320, 54, 33, "CLR", 53, cap="mid")
        self.elements.append(Knob(P(1314, 444), S(46), lambda n: r.nudge("rit_offset", n * 10), ticks=50,
                                  tip="RIT / XIT offset"))

        # LCD hot regions: wheel tunes, double-click enters a frequency
        def lcd_map(rr: QRectF) -> QRectF:
            sx, sy = LCD_RECT.width() / LCD_W, LCD_RECT.height() / LCD_H
            return QRectF(LCD_RECT.left() + rr.left() * sx, LCD_RECT.top() + rr.top() * sy,
                          rr.width() * sx, rr.height() * sy)

        self.elements.insert(0, Hot(lcd_map(VFO_A_RECT), on_wheel=lambda n, _p, sh: r.tune_a(n * (10 if sh else 1), self.step()),
                                    on_double=lambda _p: on_freq_entry("a"),
                                    tip="Scroll to tune VFO A · double-click to type a frequency"))
        self.elements.insert(0, Hot(lcd_map(VFO_B_RECT), on_wheel=lambda n, _p, sh: r.tune_b(n * (10 if sh else 1), self.step()),
                                    on_double=lambda _p: on_freq_entry("b"),
                                    tip="Scroll to tune VFO B · double-click to type a frequency"))

    # -- multifunction knobs ------------------------------------------------------------
    def _tap_shift(self) -> None:
        self.fn["shift"] = "lo" if self.fn["shift"] == "shift" else "shift"
        self.radio.tap(58)
        self.update()

    def _tap_width(self) -> None:
        self.fn["width"] = "hi" if self.fn["width"] == "width" else "width"
        self.radio.tap(59)
        self.update()

    def _spd(self) -> str:
        if self.fn["spd"]:
            return self.fn["spd"]
        return "spd" if self.radio.state.get("mode") in (3, 7) else "mic"

    def _tap_spd(self) -> None:
        self.fn["spd"] = "mic" if self._spd() == "spd" else "spd"
        self.radio.tap(57)
        self.update()

    def _tap_pwr(self) -> None:
        self.fn["pwr"] = "cmp" if self.fn["pwr"] == "pwr" else "pwr"
        self.radio.tap(56)
        self.update()

    def _edges(self) -> tuple[float, float]:
        s = self.radio.state
        shift, bw = s.get("shift", 1500), s.get("bw", 2700)
        return shift - bw / 2, shift + bw / 2

    def _set_edges(self, lo: float, hi: float) -> None:
        lo, hi = max(0.0, lo), max(lo + 50, hi)
        self.radio.set("bw", hi - lo)
        self.radio.set("shift", (lo + hi) / 2)

    def _turn_shift(self, n: int) -> None:
        step = 10 if self.radio.state.get("ic", {}).get("shift_10hz") else 50
        if self.fn["shift"] == "shift":
            self.radio.nudge("shift", n * step)
        else:
            lo, hi = self._edges()
            self._set_edges(lo + n * step, hi)

    def _turn_width(self, n: int) -> None:
        bw = self.radio.state.get("bw", 2700)
        step = 50 if bw <= 1000 else 100
        if self.fn["width"] == "width":
            self.radio.nudge("bw", n * step)
        else:
            lo, hi = self._edges()
            self._set_edges(lo, hi + n * step)

    def _turn_spd(self, n: int) -> None:
        self.radio.nudge("keyer_wpm" if self._spd() == "spd" else "mic", n)

    def _turn_pwr(self, n: int) -> None:
        self.radio.nudge("power" if self.fn["pwr"] == "pwr" else "comp", n)

    # -- painting --------------------------------------------------------------------------
    def _line(self, p: QPainter, pts: list[tuple[float, float]], color: QColor = LINE, w: float = 3.0) -> None:
        p.setPen(QPen(color, S(w)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for a, b in zip(pts, pts[1:]):
            p.drawLine(P(*a), P(*b))

    def paint_background(self, p: QPainter) -> None:
        body = R(0, 0, 1400, 515)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(10, 0, -1):
            p.setBrush(QColor(0, 0, 0, 11))
            p.drawRoundedRect(body.adjusted(-i * 0.5, -i * 0.15, i * 0.5, i * 0.9), 4 + i * 0.5, 4 + i * 0.5)
        p.setBrush(QColor("#0f0f0f"))
        p.setPen(QPen(QColor("#3a3a3a"), 0.8))
        p.drawRoundedRect(body, 4, 4)

        # section rules
        self._line(p, [(310, 10), (310, 505)], QColor("#3c3c3c"), 2.5)
        self._line(p, [(990, 236), (990, 505)], QColor("#3c3c3c"), 2.5)
        self._line(p, [(153, 40), (153, 7), (300, 7), (300, 40)], QColor("#3c3c3c"), 2.5)      # MENU/DISP bracket
        self._line(p, [(1011, 66), (1011, 77), (1090, 77)], LINE)                  # VFO bracket
        self._line(p, [(1138, 77), (1218, 77), (1218, 66)], LINE)
        self._line(p, [(1251, 219), (1251, 230), (1271, 230)], LINE)               # MESSAGE bracket
        self._line(p, [(1359, 230), (1377, 230), (1377, 219)], LINE)

        # LCD bezel + VFO A pocket (one moulding)
        bez = R(320, 10, 659, 218)
        pocket = QPainterPath()
        pocket.addRect(R(630, 222, 263, 145))
        circ = QPainterPath()
        circ.addEllipse(P(762, 367), S(132), S(132))
        pocket = pocket.united(circ).simplified()
        p.setPen(QPen(QColor("#3c3c3c"), S(2.5)))
        p.setBrush(QColor("#141414"))
        p.drawPath(pocket)
        inner = QPainterPath()
        inner.addRect(R(636, 222, 251, 145))
        ic = QPainterPath()
        ic.addEllipse(P(762, 367), S(126.5), S(126.5))
        p.setPen(QPen(QColor("#2e2e2e"), S(2)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(inner.united(ic).simplified())
        g = QLinearGradient(bez.topLeft(), bez.bottomLeft())
        g.setColorAt(0, QColor("#2c2c2c"))
        g.setColorAt(1, QColor("#1e1e1e"))
        p.setPen(QPen(QColor("#5a5a5a"), S(3)))
        p.setBrush(g)
        p.drawRoundedRect(bez, S(14), S(14))
        p.setPen(QPen(QColor("#0a0a0a"), S(2)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(bez.adjusted(S(5), S(5), -S(5), -S(5)), S(10), S(10))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#141414"))
        p.drawRect(R(633, 220, 257, 10))
        for x, y in ((337, 27), (962, 27), (337, 212), (962, 212), (645, 246), (878, 246)):
            pt.screw(p, P(x, y), S(10))
        # glass frame, brand and the slotted strip with the VFO A pointer
        p.setBrush(QColor("#000000"))
        p.drawRoundedRect(LCD_RECT.adjusted(-S(4), -S(4), S(4), S(4)), S(5), S(5))
        self._brand(p)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#3a3a3a"))
        for x0, x1 in ((357, 622), (632, 888), (895, 945)):
            p.drawRect(R(x0, 208, x1 - x0, 7))
        p.setBrush(QColor("#4a4a4a"))
        p.drawPolygon([P(750, 216), P(772, 216), P(761, 225)])

        for letter, x, y in (("A", 625, 466), ("B", 1013, 465)):
            box = R(x, y, 21, 23)
            p.setPen(QPen(QColor("#d8d8d8"), S(2.2)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box, S(3), S(3))
            pt.text(p, box, letter, 8.0, QColor("#d8d8d8"), bold=False, family=pt.SANS)

        self._jacks(p)

        # silkscreen
        for rect, s, px, col, align in self._legends:
            pt.text(p, rect, s, px, col, align, bold=False, family=pt.SANS)
        pt.text(p, R(18, 228, 40, 24), "TX", 8.6, align=L, bold=False, family=pt.SANS)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(pt.WHITE)
        p.drawRect(R(71, 238, 15, 4))
        pt.text(p, R(114, 226, 40, 28), "Δf", 9.0, align=L, bold=False, family=pt.SANS)
        for y, label in ((240, "AF"), (386, "RF / SQL")):
            pt.text(p, R(110, y - 12, 97, 24), label, SILK, align=RA, bold=False, family=pt.SANS)
            pt.text(p, R(250, y - 12, 50, 24), "SUB", SILK, align=L, bold=False, family=pt.SANS)
            # concentric-control symbol (white lines + white dot): the main control's line passes through
            # a break in the ring into the centre dot; the SUB line meets the ring that wraps around it
            cx = 227.75
            ring = QPen(pt.WHITE, S(1.75))
            ring.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(ring)
            p.setBrush(Qt.BrushStyle.NoBrush)
            rr = S(6.4)
            c0 = P(cx, y)
            # the ring is broken on the left where the main control's line passes through to the dot
            p.drawArc(QRectF(c0.x() - rr, c0.y() - rr, 2 * rr, 2 * rr), (180 + 32) * 16, (360 - 64) * 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pt.WHITE)
            p.drawRect(R(211.25, y - 1, cx - 211.25, 2))
            p.drawEllipse(P(cx, y), S(3.75), S(3.75))
            p.drawRect(R(235.5, y - 1, 9, 2))
            cy = 307 if y == 240 else 451
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(pt.WHITE)
            for ang in (45, 0, -45, 135, 180, 225):
                a = math.radians(ang)
                p.drawEllipse(P(228 + 59 * math.cos(a), cy - 59 * math.sin(a)), S(3.2), S(3.2))

        # multifunction legends, arrows and hooked hold legends
        for x, s in ((356, "SHIFT"), (402, "LO"), (497, "HI"), (542, "WIDTH"),
                     (356, "SPEED"), (402, "MIC"), (497, "CMP"), (542, "PWR")):
            y = 241 if s in ("SHIFT", "LO", "HI", "WIDTH") else 385
            self._legend_now(p, x, y, s)
        self._line(p, [(418, 241), (432, 241)], pt.WHITE, 2.5)
        self._line(p, [(465, 241), (479, 241)], pt.WHITE, 2.5)
        self._legend_now(p, 449, 241, "CUT")
        for (cx, cy), hold in ((MF_KNOBS["shift"], "NORM"), (MF_KNOBS["width"], "I/II"),
                               (MF_KNOBS["spd"], "DELAY"), (MF_KNOBS["pwr"], "MON")):
            pt.arc_arrows(p, P(cx, cy), S(41), start=162, span=-144, width=S(2.6))
            self._legend_now(p, cx - 43, cy + 1, "-", px=8.5)
            self._legend_now(p, cx + 44, cy + 1, "+", px=8.5)
            self._line(p, [(cx + 20, cy + 27), (cx + 27, cy + 34), (cx + 37, cy + 34)], pt.YELLOW, 2.6)
            pt.text(p, R(cx + 40, cy + 22, 80, 24), hold, HOLD, pt.YELLOW, L, bold=False,
                    family="Liberation Serif" if hold == "I/II" else pt.SANS)

        # RIT/XIT offset LED arc
        p.setPen(QPen(QColor("#8a8a8a"), S(2.4)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        rr = S(63)
        c = P(1314, 444)
        for a0, a1 in ((45, 79), (101, 135)):
            p.drawArc(QRectF(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr), a0 * 16, (a1 - a0) * 16)
        self._legend_now(p, 1254, 432, "–", px=9)
        self._legend_now(p, 1377, 432, "+", px=9)

    def _legend_now(self, p: QPainter, x: float, y: float, s: str, color: QColor = pt.WHITE,
                    px: float = SILK) -> None:
        pt.text(p, R(x - 60, y - 12, 120, 24), s, px, color, C, bold=False, family=pt.SANS)

    def _brand(self, p: QPainter) -> None:
        """Model name in spaced small caps on the bezel (no maker's logo or name)."""
        f = QFont("Liberation Serif")
        f.setPixelSize(round(S(25) * 4))
        f.setBold(True)
        f.setCapitalization(QFont.Capitalization.SmallCaps)
        f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 140)
        p.save()
        p.translate(P(340, 10))
        p.scale(0.25, 0.25)
        p.setFont(f)
        p.setPen(pt.WHITE)
        p.drawText(QRectF(0, 0, S(620) * 4, S(36) * 4), C, "K3   Transceiver")
        p.restore()

    def _jacks(self, p: QPainter) -> None:
        self._legend_now(p, 78, 284, "PHONES", px=SILK)
        self._legend_now(p, 78, 385, "MIC", px=SILK)
        c = P(78, 324)
        for r_, col in ((25, "#2a2a2a"), (21, "#000000"), (16, "#b0b0b0"), (13, "#000000")):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col))
            p.drawEllipse(c, S(r_), S(r_))
        c = P(78, 450)
        g = QLinearGradient(c - QPointF(S(50), 0), c + QPointF(S(50), 0))
        g.setColorAt(0, QColor("#202020"))
        g.setColorAt(0.5, QColor("#cfcfcf"))
        g.setColorAt(1, QColor("#e8e8e8"))
        p.setPen(QPen(QColor("#000"), S(1)))
        p.setBrush(g)
        p.drawEllipse(c, S(50), S(50))
        p.setPen(QPen(QColor("#9a9a9a"), S(2)))
        p.setBrush(QColor("#050505"))
        p.drawEllipse(c, S(40), S(40))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(8):
            a = math.radians(90 + i * 360 / 7) if i < 7 else None
            pos = c if a is None else c + QPointF(math.cos(a), -math.sin(a)) * S(25)
            pg = QRadialGradient(pos - QPointF(S(1.5), S(1.5)), S(5))
            pg.setColorAt(0, QColor("#f0f0f0"))
            pg.setColorAt(1, QColor("#5a5a5a"))
            p.setBrush(pg)
            p.drawEllipse(pos, S(4.5), S(4.5))

    def paint_dynamic(self, p: QPainter) -> None:
        s = self.radio.state
        up = self.radio.connected
        self.lcd.paint(p, LCD_RECT, s, up)
        # LEDs
        tx = bool(up and s.get("tx"))          # from TQ, polled every fast tick
        delta_f = bool(up and (s.get("split") or s.get("rit") or s.get("xit")))
        pt.led(p, P(57, 240), RED, tx, S(7.2))
        pt.led(p, P(99, 240), YELLOW_LED, delta_f, S(7.2))
        f = self.fn
        spd = self._spd()
        for (x, y), on in (((357, 256), f["shift"] == "shift"), ((402, 256), f["shift"] == "lo"),
                           ((497, 256), f["width"] == "hi"), ((542, 256), f["width"] == "width"),
                           ((357, 400), spd == "spd"), ((402, 400), spd == "mic"),
                           ((497, 400), f["pwr"] == "cmp"), ((542, 400), f["pwr"] == "pwr")):
            pt.led_bar(p, P(x, y), GREEN, up and on, S(19), S(7))
        # offset LEDs only light while RIT or XIT is on
        ofs = s.get("rit_offset", 0) if up and (s.get("rit") or s.get("xit")) else None
        pt.led(p, P(1259, 411), YELLOW_LED, ofs is not None and ofs < 0, S(7))
        pt.led(p, P(1314, 380), GREEN, ofs == 0, S(7))
        pt.led(p, P(1369, 411), AMBER, ofs is not None and ofs > 0, S(7))
