"""K3 LCD renderer (layout after the Owner's Manual front-panel drawing).

VFO A (7-segment) mirrors the radio's DS text; VFO B (13/14-segment) mirrors DB.
Drawn in logical LCD coordinates (W x H), placed into any rect by the caller.
"""
from __future__ import annotations

import math
import time
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient

from .. import protocol as P
from ..kit import painting as pt

W, H = 860.0, 202.0

INK = QColor("#16110a")
GHOST = QColor(0, 0, 0, 0)        # inactive segments/icons are invisible on the real LCD
BG_TOP = QColor("#ffc700")
BG_BOT = QColor("#fbc23e")

VFO_A_RECT = QRectF(322, 15, 420, 72)
VFO_B_RECT = QRectF(506, 128, 240, 50)
A_BOX = QRectF(754, 57, 24, 21)
B_BOX = QRectF(754, 136, 24, 22)

ALIGN_L = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
ALIGN_R = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
ALIGN_C = Qt.AlignmentFlag.AlignCenter


def db_cells(text: str, n: int = 8) -> tuple[list[P.Cell], set[int]]:
    """VFO B text -> n right-aligned cells; '.' and ':' attach to the left of the next cell."""
    cells: list[tuple[str, bool]] = []
    colon_at: set[int] = set()
    dp = colon = False
    for ch in text:
        if ch == ".":
            dp = True
            continue
        if ch == ":":
            colon = True
            continue
        if colon:
            colon_at.add(len(cells))
        cells.append((ch, dp))
        dp = colon = False
    drop = max(0, len(cells) - n)
    cells = cells[drop:]
    pad = n - len(cells)
    colons = {i - drop + pad for i in colon_at if i - drop >= 0}
    return [(" ", False)] * pad + cells, colons


class LcdRenderer:
    def paint(self, p: QPainter, rect: QRectF, s: dict[str, Any], connected: bool) -> None:
        p.save()
        p.translate(rect.topLeft())
        p.scale(rect.width() / W, rect.height() / H)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(BG_TOP)
        p.drawRect(QRectF(0, 0, W, H))
        glow = QRadialGradient(QPointF(W * 0.2, H * 1.05), W * 0.5)
        glow.setColorAt(0, QColor(247, 168, 92, 255))
        glow.setColorAt(0.55, QColor(250, 180, 70, 150))
        glow.setColorAt(1, QColor(255, 199, 0, 0))
        p.setBrush(glow)
        p.drawRect(QRectF(0, 0, W, H))
        if not connected:
            pt.seg_cells(p, VFO_A_RECT, [], 8, INK, GHOST)
            pt.seg_cells(p, VFO_B_RECT, [(c, False) for c in "  NO CAT"], 8, INK, GHOST,
                         fourteen=True, skew=0.05, weight=0.13)
            p.restore()
            return
        cells = s.get("ds") or P.freq_cells(s.get("vfo_a", 0))
        pt.seg_cells(p, VFO_A_RECT, cells, 8, INK, GHOST, skew=0.1, weight=0.17)
        b_cells, colons = db_cells(s.get("db", ""))
        pt.seg_cells(p, VFO_B_RECT, b_cells, 8, INK, GHOST, fourteen=True, skew=0.05, weight=0.13,
                     colons=colons)
        self._bargraph(p, s)
        self._filter(p, s)
        self._vfo_icons(p, s)
        self._icons(p, s)
        p.restore()

    # -- pieces ---------------------------------------------------------------------
    def _t(self, p: QPainter, x: float, y: float, w: float, h: float, s: str, px: float,
           on: bool = True, align=ALIGN_L, bold: bool = True) -> None:
        pt.text(p, QRectF(x, y, w, h), s, px, INK if on else GHOST, align, bold)

    def _bargraph(self, p: QPainter, s: dict[str, Any]) -> None:
        """K3 bargraph: S-meter ruler on top, 21 bars, SWR and RF (or CMP and ALC) rulers below."""
        tx = bool(s.get("bar_tx"))
        bars = int(s.get("bar", 0))
        tm = s.get("tx_meter", 0)
        x0, pitch, bw = 38.0, 11.25, 6.0

        def tx_(i: float) -> float:
            return x0 + i * pitch

        def tick(x: float, y0: float, y1: float, major: bool) -> None:
            p.setPen(QPen(INK, 2.0 if major else 1.2))
            p.drawLine(QPointF(x, y0), QPointF(x, y1))

        # CWT's tuning aid isn't available over CAT, so the meter always shows the full S scale
        # (with CWT on the radio reports 00-09, which still lands on S1..S9).
        span = 20
        top_labels = {0: "S1", 2: "3", 4: "5", 6: "7", 8: "9", 12: "+20", 16: "40", 20: "60"}
        ticks = list(range(21))

        # top ruler: labels, baseline, ticks rising from it
        for i, lab in top_labels.items():
            self._t(p, tx_(i) - 17, 35, 34, 16, lab, 12.5, align=ALIGN_C)
        p.setPen(QPen(INK, 1.6))
        p.drawLine(QPointF(tx_(0) - 2, 57), QPointF(tx_(span) + 2, 57))
        for i in ticks:
            tick(tx_(i), 51 if i in top_labels else 53, 57, i in top_labels)

        # bars
        if tx:
            # right half: RF power (TM0, BG 00-12) or ALC (TM1, BG 00-07)
            lit = {9 + i for i in range(min(12, bars))}
            if tm == 0 and bars:
                # left half: SWR. Ticks 0..7 are 1.0, 1.25, 1.5, 1.75, 2 (labelled), 2.5, 3 (labelled), 3.5+;
                # every bar up to and including the reading's tick is lit, like the S-meter
                swr = s.get("swr") or 1.0
                pos = (swr - 1.0) * 4 if swr <= 2 else 4 + (swr - 2.0) * 2
                lit |= set(range(min(8, int(pos + 1e-6) + 1)))
            # (TM1's CMP reading isn't available over CAT, so the left half stays dark)
        else:
            lit = set(range(min(bars, 21)))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(INK)
        for i in lit:
            p.drawRect(QRectF(tx_(i) - bw / 2, 66, bw, 20))

        # bottom rulers (two segments), ticks hanging down, labels below
        if tm == 0:
            segs = ((0, 7, {0: "SWR", 4: "2", 6: "3"}), (9, 20, {9: "RF", 14: "50", 19: "100"}))
        else:
            segs = ((0, 7, {0: "CMP", 4: "10", 6: "20"}), (9, 20, {9: "ALC"}))
        for a, b, labels in segs:
            p.setPen(QPen(INK, 1.6))
            p.drawLine(QPointF(tx_(a) - 2, 96), QPointF(tx_(b) + 2, 96))
            for i in range(a, b + 1):
                tick(tx_(i), 96, 102 if i in labels else 100, i in labels)
            for i, lab in labels.items():
                if i == a:
                    self._t(p, tx_(i) - 4, 103, 44, 16, lab, 12.5, align=ALIGN_L)
                else:
                    self._t(p, tx_(i) - 17, 103, 34, 16, lab, 12.5, align=ALIGN_C)

    # filter graphic: a strip of alternating up/down triangle segments on a baseline
    # Passband graphic, measured from photos of the K3 LCD. Along a 10-unit bar there are 13 fixed
    # segments: 3 slanted bars on the left, 7 triangles in the centre (4 up, 3 down) and 3 bars slanted
    # the other way on the right. Each is a quad between two divider lines given as (bottom, top) in units.
    FG_X0, FG_U = 78.0, 15.0                      # bar starts at x0; one unit = 15 px; bar is 10 units
    FG_BASE, FG_TOP = 172.0, 143.0
    FG_MARKS = (2, 8)                             # fixed markers under the baseline (units)
    _S = 0.35                                     # slant of the bars, in units
    FG_LINES = ((0, _S), (1, 1 + _S), (2, 2 + _S),
                # centre triangles are symmetric: apexes sit midway between base corners
                (3, 3.5), (4, 3.5), (4, 4.5), (5, 4.5), (5, 5.5), (6, 5.5), (6, 6.5), (7, 6.5),
                (8, 8 - _S), (9, 9 - _S), (10, 10 - _S))
    FG_CENTERS = (0.5, 1.5, 2.5, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 6.5, 7.5, 8.5, 9.5)

    @staticmethod
    def filter_span(s: dict[str, Any]) -> tuple[float, float] | None:
        """Passband as (lo, hi) in bar units (0..10), or None (FM / unknown).

        Calibrated against the radio: SSB shows the whole triangle block from 1.6 kHz, passes the
        markers at 2.6 kHz (2.7 kHz lights units 1..9) and fills the bar at 3.6 kHz; CW 400 Hz centred lights 3..7 (2..6 with SHIFT 50 Hz low), CW at its widest 0..8 (shifted).
        CW width is roughly logarithmic; the other modes are linear."""
        mode, bw = s.get("mode", 2), s.get("bw")
        if not bw or mode == 4:
            return None
        if mode in (3, 7):
            w = 4 + 1.452 * math.log2(max(bw, 50) / 400)
            # centred when SHIFT equals the CW pitch; the photos (shift 500, pitch 550) put it 1 unit left
            pitch = s.get("pitch", 600)
            center = 5 + (s.get("shift", pitch) - pitch) / 50
        else:
            # SSB/DATA, from the radio: whole triangle block (4 units) at 1.6 kHz, past the markers
            # (8 units) at 2.6 kHz, whole bar (10 units) at 3.6 kHz. AM is scaled by 5/4 (widest 5 kHz).
            k = 1.25 if mode == 5 else 1.0
            f = bw / k
            w = 4 + (f - 1600) / 250 if f <= 2600 else 8 + (f - 2600) / 500
            center = 5 + (s.get("shift", 1500) - 1500) / (250 * k)
        return center - w / 2, center + w / 2

    @staticmethod
    def filter_lit(s: dict[str, Any]) -> list[int]:
        """Indices of the lit segments (always a contiguous run, at least one)."""
        span = LcdRenderer.filter_span(s)
        if span is None:
            return []
        lo, hi = span
        cs = LcdRenderer.FG_CENTERS
        zone = range(3, 10)
        # an outer bar lights only when the passband covers it completely
        lit = [i for i, c in enumerate(cs)
               if ((lo <= c < hi - 1e-6) if i in zone else (lo <= c - 0.5 + 1e-6 and c + 0.5 - 1e-6 <= hi))]
        # The radio only ever shows the triangle block whole, or as three triangles (up-down-up);
        # it never shows a partial block ending on a down-triangle.
        bars = [i for i in lit if i not in zone]
        if bars or (hi - lo) >= 4 - 1e-6:        # 4 units = SSB 1.6 kHz / CW 400 Hz
            run = bars + ([] if bars and lo >= 7 or bars and hi <= 3 else list(zone))
            return sorted(set(run))
        mid = (lo + hi) / 2
        first = min((3, 5, 7), key=lambda k: abs(cs[k + 1] - mid))   # D of each up-down-up triple
        return [first, first + 1, first + 2]

    def _filter(self, p: QPainter, s: dict[str, Any]) -> None:
        x0, u, base, top = self.FG_X0, self.FG_U, self.FG_BASE, self.FG_TOP
        p.setPen(QPen(INK, 2.0))
        p.drawLine(QPointF(x0 - 2, base + 1.5), QPointF(x0 + 10 * u + 2, base + 1.5))
        for k in self.FG_MARKS:
            mx = x0 + k * u
            path = QPainterPath()
            path.moveTo(mx, base + 5)
            path.lineTo(mx - 4.5, base + 11)
            path.lineTo(mx + 4.5, base + 11)
            path.closeSubpath()
            p.fillPath(path, INK)
        g = 0.45                                         # half the thin gap between segments
        X = lambda v: x0 + v * u                         # noqa: E731
        for i in self.filter_lit(s):
            (b0, t0), (b1, t1) = self.FG_LINES[i], self.FG_LINES[i + 1]
            bl, br = X(b0) + g, X(b1) - g
            tl, tr = X(t0) + g, X(t1) - g
            if br < bl:                                  # down-triangle: apex on the baseline
                bl = br = (X(b0) + X(b1)) / 2
            if tr < tl:                                  # up-triangle: apex at the top
                tl = tr = (X(t0) + X(t1)) / 2
            poly = QPainterPath()
            poly.moveTo(bl, base)
            poly.lineTo(tl, top)
            poly.lineTo(tr, top)
            poly.lineTo(br, base)
            poly.closeSubpath()
            p.fillPath(poly, INK)
        preset_ii = s.get("ic", {}).get("preset_ii")
        pt.text(p, QRectF(236, 140, 40, 28), "II" if preset_ii else "I", 21, INK, ALIGN_L, True, "Liberation Serif")
        xf = s.get("xfil")
        if xf:
            p.setPen(QPen(INK, 1.8))
            p.drawLine(QPointF(322, 159), QPointF(322, 151))
            p.drawLine(QPointF(322, 151), QPointF(364, 151))
            p.drawLine(QPointF(414, 151), QPointF(457, 151))
            p.drawLine(QPointF(457, 151), QPointF(457, 159))
            self._t(p, 362, 142, 54, 18, "XFIL", 15, align=ALIGN_C)
            # FL1..FL5 have fixed slots across the bracket in numerical order; only the active one is lit
            if 1 <= xf <= 5:
                slot = (457 - 322) / 5
                self._t(p, 322 + (xf - 1) * slot - 2, 161, slot + 4, 20, f"FL{xf}", 15, align=ALIGN_C)

    def _box(self, p: QPainter, r: QRectF, letter: str, on: bool = True) -> None:
        p.setPen(QPen(INK if on else GHOST, 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 3, 3)
        self._t(p, r.left(), r.top(), r.width(), r.height(), letter, 16, on, ALIGN_C)

    def _tri(self, p: QPainter, pts: list[tuple[float, float]], on: bool) -> None:
        path = QPainterPath()
        path.moveTo(*pts[0])
        for xy in pts[1:]:
            path.lineTo(*xy)
        path.closeSubpath()
        p.fillPath(path, INK if on else GHOST)

    def _vfo_icons(self, p: QPainter, s: dict[str, Any]) -> None:
        self._box(p, A_BOX, "A")
        self._box(p, B_BOX, "B")
        ic = s.get("ic", {})
        tx_on = not ic.get("tx_test") or int(time.monotonic() * 2) % 2 == 0  # flashes in TEST
        if not s.get("split"):
            self._tri(p, [(766, 82), (759, 93), (773, 93)], tx_on)
            self._t(p, 749, 94, 34, 18, "TX", 15, on=tx_on, align=ALIGN_C)
        else:
            self._tri(p, [(766, 133), (759, 123), (773, 123)], tx_on)
            self._t(p, 749, 105, 34, 18, "TX", 15, on=tx_on, align=ALIGN_C)
        # mode annunciator column, top to bottom; only the active ones are visible
        mode = s.get("mode")
        col_x, y0, pitch = 798, 6, 27
        rows = [("LSB", mode == 1), ("USB", mode == 2), ("CW", mode in (3, 7)),
                ("REV", mode in (7, 9)), ("DATA", mode in (6, 9)), ("AM", mode == 5), ("FM", mode == 4)]
        for i, (name, on) in enumerate(rows):
            self._t(p, col_x, y0 + i * pitch, 46, 20, name, 15, on, ALIGN_L)
        am_y, fm_y = y0 + 5 * pitch, y0 + 6 * pitch
        self._t(p, col_x + 25, am_y, 30, 20, "-S", 15, mode == 5 and bool(ic.get("am_sync")), ALIGN_L)
        self._t(p, col_x + 27, fm_y, 20, 20, "T", 15, mode == 4 and bool(ic.get("pl_tone")), ALIGN_L)
        # padlocks: above the A box for VFO A, below the B box for VFO B
        for on, c in ((s.get("lock"), QPointF(766, 42)), (s.get("lock_b"), QPointF(766, 176))):
            if on:
                self._padlock(p, c)

    def _padlock(self, p: QPainter, c: QPointF) -> None:
        p.setPen(QPen(INK, 2.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(c.x() - 4.5, c.y() - 9, 9, 11), 0, 180 * 16)
        p.drawLine(QPointF(c.x() - 4.5, c.y() - 3.5), QPointF(c.x() - 4.5, c.y() - 1))
        p.drawLine(QPointF(c.x() + 4.5, c.y() - 3.5), QPointF(c.x() + 4.5, c.y() - 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(INK)
        p.drawRoundedRect(QRectF(c.x() - 7, c.y() - 1, 14, 10), 1.5, 1.5)

    def _icons(self, p: QPainter, s: dict[str, Any]) -> None:
        di = s.get("ds_icons", {})
        ic = s.get("ic", {})
        agc = s.get("agc")
        ant = 2 if (di.get("ant2") or s.get("ant") == 2) else 1
        vox = bool(s.get("vox") or ic.get("vox_voice") or ic.get("vox_cw"))
        # row under VFO A, left to right as on the radio
        row1 = [("VOX", vox, 296), ("QSK", ic.get("full_qsk"), 336), (f"ANT {ant}", True, 378),
                ("RX", di.get("rx_ant", s.get("rx_ant")), 428), ("ATU", di.get("atu"), 458),
                ("RIT", di.get("rit", s.get("rit")), 504), ("XIT", di.get("xit", s.get("xit")), 540)]
        # second row: AGC, ATT, PRE (CWT is shown in the bargraph)
        row2 = [("AGC-F" if agc == 2 else "AGC-S", agc is not None, 279),
                ("ATT", di.get("att", s.get("att")), 376), ("PRE", di.get("preamp", s.get("preamp")), 420)]
        # NTCH (with MAN under it) sits left of the filter graphic; NB / NR stack right of XFIL
        stacked = [("NTCH", di.get("notch"), 20, 141), ("MAN", di.get("man_notch"), 20, 160),
                   ("NB", di.get("nb", s.get("nb")), 466, 141), ("NR", di.get("nr"), 466, 160)]
        for name, on, x in row1:
            self._t(p, x, 96, 64, 18, name, 15, bool(on))
        self._t(p, 640, 96, 64, 18, "SPLT", 15, bool(s.get("split")))
        for name, on, x in row2:
            self._t(p, x, 119, 64, 18, name, 15, bool(on))
        for name, on, x, y in stacked:
            self._t(p, x, y, 64, 18, name, 15, bool(on))
        sub_on = bool(di.get("sub") or ic.get("sub_on"))
        r = QRectF(584, 96, 45, 19)
        p.setPen(QPen(INK if sub_on else GHOST, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 3, 3)
        self._t(p, r.left(), r.top(), r.width(), r.height(), "SUB", 14, sub_on, ALIGN_C)
