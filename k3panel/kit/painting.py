"""Drawing primitives shared by the painted K3 and P3 panels.

Everything is drawn in a panel's own design coordinates; the surface scales the painter.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath,
                           QPainterPathStroker, QPen,
                           QPolygonF, QRadialGradient, QTransform)

WHITE = QColor("#f2f2f0")
YELLOW = QColor("#f2ee2a")      # secondary (HOLD) legends
ORANGE = QColor("#f39222")      # keypad digits, FREQ ENT legend
KEY_TEXT = QColor("#16171a")
DIGIT = ORANGE
SANS = "Liberation Sans"        # the K3 silkscreen is an Arial/Helvetica face
# cap finishes: (top, bottom, edge)
CAPS = {
    "mid": (QColor("#959595"), QColor("#7c7c7c"), QColor("#a8a8a8")),   # BAND/MODE, POWER, memories, RIT/XIT/CLR
    "dark": (QColor("#474747"), QColor("#363636"), QColor("#555555")),  # most K3 keys
    "amber": (QColor("#474747"), QColor("#363636"), QColor("#555555")), # FREQ ENT (dark cap, orange legend)
    "pale": (QColor("#e2e4e6"), QColor("#a9adb2"), QColor("#f4f4f4")),  # P3 caps
}
INKS = {"amber": ORANGE, "pale": KEY_TEXT}


def _cap_brush(r: QRectF, cap: str, pressed: bool) -> tuple[QLinearGradient, QColor]:
    top, bot, _edge = CAPS.get(cap, CAPS["dark"])
    if pressed:
        top, bot = bot.darker(118), top.darker(118)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, top)
    g.setColorAt(1, bot)
    return g, INKS.get(cap, WHITE)


_FONTS: dict[tuple[str, float, bool], QFont] = {}


def font(px: float, bold: bool = True, family: str = "Noto Sans") -> QFont:
    key = (family, px, bold)
    f = _FONTS.get(key)
    if f is None:
        f = QFont(family)
        f.setPixelSize(max(1, round(px * 4)))  # drawn 4x larger, then scaled down: crisp tiny text
        f.setBold(bold)
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        _FONTS[key] = f
    return f


def text(p: QPainter, rect: QRectF, s: str, px: float, color: QColor = WHITE,
         align=Qt.AlignmentFlag.AlignCenter, bold: bool = True, family: str = "Noto Sans") -> None:
    """Draw text of design-size px (works at any painter scale, including fractional px)."""
    p.save()
    p.translate(rect.topLeft())
    p.scale(0.25, 0.25)
    p.setFont(font(px, bold, family))
    p.setPen(color)
    p.drawText(QRectF(0, 0, rect.width() * 4, rect.height() * 4), align, s)
    p.restore()


def _chevron(p: QPainter, c: QPointF, size: float, up: bool, color: QColor) -> None:
    d = -1 if up else 1
    pen = QPen(color, size * 0.32)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolyline(QPolygonF([c + QPointF(-size * 0.6, -d * size * 0.3), c + QPointF(0, d * size * 0.3),
                              c + QPointF(size * 0.6, -d * size * 0.3)]))


def key(p: QPainter, r: QRectF, label: str = "", sub: str = "", pressed: bool = False,
        round_key: bool = False, label_px: float = 5.2, cap: str = "dark", corners: str = "all",
        bold: bool | None = None) -> None:
    """A K3/P3-style pushbutton: black recess, flat cap with a light bevel edge, legend on the cap."""
    rr = min(r.width(), r.height()) * (0.5 if round_key else 0.16)
    top, bot, edge = CAPS.get(cap, CAPS["dark"])
    ext = {"all": (0, 0), "left": (0, rr * 2), "right": (rr * 2, 0), "none": (rr * 2, rr * 2)}[corners]
    pad = min(r.width(), r.height()) * 0.07
    p.save()
    clip = r.adjusted(-pad, -pad, pad, pad)
    if corners in ("left", "none"):
        clip.setRight(r.right())
    if corners in ("right", "none"):
        clip.setLeft(r.left())
    p.setClipRect(clip)
    # recess
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#050505"))
    p.drawRoundedRect(r.adjusted(-pad - ext[0], -pad, pad + ext[1], pad), rr + pad, rr + pad)
    body = r.translated(0, 0.35) if pressed else r
    g, ink = _cap_brush(body, cap, pressed)
    p.setBrush(g)
    p.setPen(QPen(edge if not pressed else edge.darker(130), max(0.35, pad * 0.45)))
    p.drawRoundedRect(body.adjusted(-ext[0], 0, ext[1], 0), rr, rr)
    p.restore()
    if corners in ("left", "right"):
        p.setPen(QPen(QColor(0, 0, 0, 110), 0.5))
        x = body.right() if corners == "left" else body.left()
        p.drawLine(QPointF(x, body.top() + 1), QPointF(x, body.bottom() - 1))
    if bold is None:
        bold = cap == "mid"
    if label in ("∨", "∧"):
        _chevron(p, body.center(), label_px * 0.75, label == "∧", WHITE)
    elif sub:
        text(p, QRectF(body.left(), body.top() + body.height() * 0.02, body.width(), body.height() * 0.52),
             label, label_px, ink, bold=bold, family=SANS)
        if sub == "◂┘":   # the AFX key's enter arrow
            c = QPointF(body.center().x(), body.top() + body.height() * 0.72)
            w = body.width() * 0.22
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(DIGIT)
            p.drawRect(QRectF(c.x() + w * 0.55, c.y() - w * 0.55, w * 0.28, w * 0.7))
            p.drawRect(QRectF(c.x() - w * 0.4, c.y() - w * 0.05, w * 1.23, w * 0.2))
            p.drawPolygon(QPolygonF([c + QPointF(-w * 0.9, w * 0.05), c + QPointF(-w * 0.35, -w * 0.32),
                                     c + QPointF(-w * 0.35, w * 0.42)]))
        else:
            text(p, QRectF(body.left(), body.top() + body.height() * 0.46, body.width(), body.height() * 0.5),
                 sub, label_px * 1.05, DIGIT, bold=True, family=SANS)
    elif label:
        lines = label.split("\n")
        text(p, body, "\n".join(lines), label_px if len(lines) == 1 else label_px * 0.88, ink, bold=bold,
             family=SANS)


def quad_polygon(c: QPointF, r_in: float, r_out: float, quadrant: int, gap: float, inset: float) -> QPolygonF:
    """Message-pad petal outline (quarter ring cut square by a cross-shaped gap), shrunk by inset."""
    sx = -1.0 if quadrant in (0, 2) else 1.0
    sy = -1.0 if quadrant in (0, 1) else 1.0
    ro, ri, g = r_out - inset, r_in + inset, gap / 2 + inset

    def arc(r: float, n: int) -> list[tuple[float, float]]:
        if r <= g * math.sqrt(2):
            return [(g, g)]
        a0 = math.asin(g / r)
        a1 = math.pi / 2 - a0
        return [(r * math.cos(a0 + (a1 - a0) * i / n), r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]

    pts = arc(ro, 40) + list(reversed(arc(ri, 20)))
    return QPolygonF([QPointF(c.x() + sx * x, c.y() + sy * y) for x, y in pts])


def quad_key(p: QPainter, c: QPointF, r_in: float, r_out: float, quadrant: int, label: str,
             pressed: bool = False, label_px: float = 4.6) -> None:
    """One petal of the K3's round message pad (0=top-left, 1=top-right, 2=bottom-left, 3=bottom-right).
    Drawn as an inset polygon outlined with a round pen, which rounds every corner evenly."""
    gap = r_out * 0.24
    rr = r_out * 0.11
    poly = quad_polygon(c, r_in, r_out, quadrant, gap, rr)
    if pressed:
        poly.translate(0, r_out * 0.01)

    def blob(color_or_brush, width: float) -> None:
        pen = QPen(color_or_brush, width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(color_or_brush)
        p.drawPolygon(poly)

    blob(QColor("#050505"), 2 * rr + r_out * 0.09)          # recess
    blob(CAPS["mid"][2], 2 * rr)                              # bevel edge
    g, _ink = _cap_brush(poly.boundingRect(), "mid", pressed)
    pen = QPen(QBrush(g), 2 * rr - r_out * 0.04)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(g)
    p.drawPolygon(poly)
    ang = math.radians({0: 135, 1: 45, 2: 225, 3: 315}[quadrant])
    rc = r_in + (r_out - r_in) * 0.52
    lc = c + QPointF(math.cos(ang), -math.sin(ang)) * rc
    text(p, QRectF(lc.x() - 12, lc.y() - 6, 24, 12), label, label_px, WHITE, bold=True, family=SANS)


def led(p: QPainter, c: QPointF, color: QColor, on: bool, r: float = 2.0, mount: bool = True) -> None:
    """Round panel LED in a dark bezel. Unlit LEDs show their coloured lens, dimmed."""
    if mount:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#555555"))
        p.drawEllipse(c, r * 1.28, r * 1.28)
    if on:
        glow = QRadialGradient(c, r * 3.0)
        glow.setColorAt(0, QColor(color.red(), color.green(), color.blue(), 150))
        glow.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, r * 3.0, r * 3.0)
    g = QRadialGradient(c - QPointF(r * 0.35, r * 0.4), r * 1.25)
    base = color if on else color.darker(330)
    g.setColorAt(0, base.lighter(175) if on else base.lighter(150))
    g.setColorAt(1, base)
    p.setBrush(g)
    p.setPen(QPen(QColor("#050505"), r * 0.12))
    p.drawEllipse(c, r, r)


def led_bar(p: QPainter, c: QPointF, color: QColor, on: bool, w: float = 7.0, h: float = 2.6) -> None:
    """Rectangular panel LED in a grey frame (the K3 multifunction-knob indicators)."""
    r = QRectF(c.x() - w / 2, c.y() - h / 2, w, h)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#4a4a4a"))
    p.drawRoundedRect(r.adjusted(-h * 0.22, -h * 0.22, h * 0.22, h * 0.22), h * 0.3, h * 0.3)
    if on:
        glow = QRadialGradient(c, w * 0.85)
        glow.setColorAt(0, QColor(color.red(), color.green(), color.blue(), 120))
        glow.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
        p.setBrush(glow)
        p.drawEllipse(c, w * 0.85, w * 0.5)
    g = QRadialGradient(c, w * 0.55)
    base = color if on else color.darker(420)
    g.setColorAt(0, base.lighter(190 if on else 130))
    g.setColorAt(1, base)
    p.setBrush(g)
    p.drawRect(r)


def arc_arrows(p: QPainter, c: QPointF, r: float, color: QColor = WHITE, start: float = 215,
               span: float = -250, width: float = 0.6) -> None:
    """Curved double-headed arrow around a knob (the K3's turn indicators). Angles in degrees, CCW."""
    rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
    p.setPen(QPen(color, width))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(rect, int(start * 16), int(span * 16))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    for ang, sgn in ((start, 1.0), (start + span, -1.0)):
        a = math.radians(ang)
        tip = c + QPointF(math.cos(a), -math.sin(a)) * r
        # tangent continuing past the end of the arc, outward radius
        t = QPointF(-math.sin(a), -math.cos(a)) * (sgn if span < 0 else -sgn)
        n = QPointF(math.cos(a), -math.sin(a))
        hl, hw = r * 0.26, r * 0.13
        p.drawPolygon(QPolygonF([tip + t * hl * 0.55, tip - t * hl * 0.45 + n * hw,
                                 tip - t * hl * 0.45 - n * hw]))


def _knurl_ring(p: QPainter, c: QPointF, r: float, angle: float, n: int, teeth: str) -> None:
    """Metallic knurled skirt. teeth: 'scallop' (gain/encoder knobs) or 'tooth' (VFO knobs)."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 170))
    p.drawEllipse(c + QPointF(0, r * 0.04), r * 1.03, r * 1.03)
    g = QConicalGradient(c, 135)
    for pos, col in ((0, "#a8a8a8"), (0.12, "#6a6a6a"), (0.3, "#3a3a3a"), (0.5, "#262626"),
                     (0.7, "#444444"), (0.88, "#7a7a7a"), (1, "#a8a8a8")):
        g.setColorAt(pos, QColor(col))
    p.setBrush(g)
    p.setPen(QPen(QColor("#050505"), r * 0.025))
    if teeth == "scallop":
        # gear-like skirt: n flat-topped teeth
        pts = []
        for i in range(n):
            a0 = math.radians(angle + i * 360 / n)
            step = 2 * math.pi / n
            for frac, rad in ((0.0, 0.9), (0.18, 1.0), (0.62, 1.0), (0.8, 0.9)):
                aa = a0 + frac * step
                pts.append(c + QPointF(math.cos(aa), math.sin(aa)) * r * rad)
        p.drawPolygon(QPolygonF(pts))
    else:
        p.drawEllipse(c, r, r)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(n):
        a = math.radians(angle + i * 360 / n)
        u = QPointF(math.cos(a), math.sin(a))
        if teeth == "scallop":
            continue
        else:
            v = QPointF(-u.y(), u.x())
            w = math.pi * r / n * 0.55
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawPolygon(QPolygonF([c + u * r * 0.99 + v * w, c + u * r * 0.99 - v * w, c + u * r * 0.9]))


def _face(p: QPainter, c: QPointF, r: float) -> None:
    p.setPen(QPen(QColor("#101010"), r * 0.05))
    p.setBrush(QColor("#151515"))
    p.drawEllipse(c, r * 1.04, r * 1.04)
    g = QRadialGradient(c - QPointF(r * 0.25, r * 0.3), r * 1.3)
    g.setColorAt(0, QColor("#3a3a3a"))
    g.setColorAt(1, QColor("#2b2b2b"))
    p.setPen(QPen(QColor(255, 255, 255, 28), r * 0.03))
    p.setBrush(g)
    p.drawEllipse(c, r, r)


def knob(p: QPainter, c: QPointF, r: float, angle: float, style: str = "small",
         angle_outer: float | None = None) -> None:
    """style: 'vfo' (VFO A: big finger dimple), 'plain' (VFO B), 'small' (encoder),
    'dual' (concentric pots: inner pointer + outer-ring pointer)."""
    if style == "dual":
        # concentric pots: outer ring (SUB) with big gear teeth, inner knob (main) with fine knurl
        ao = angle_outer if angle_outer is not None else 135.0
        _knurl_ring(p, c, r, ao, 12, "scallop")
        p.setPen(QPen(QColor("#050505"), r * 0.03))
        p.setBrush(QColor("#101010"))
        p.drawEllipse(c, r * 0.8, r * 0.8)
        _knurl_ring(p, c, r * 0.77, angle, 20, "scallop")
        _face(p, c, r * 0.6)
        uo = QPointF(math.cos(math.radians(ao)), math.sin(math.radians(ao)))
        ui = QPointF(math.cos(math.radians(angle)), math.sin(math.radians(angle)))
        pen = QPen(WHITE, max(0.6, r * 0.06))
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        p.drawLine(c + uo * r * 0.8, c + uo * r * 0.95)      # outer-ring index
        p.drawLine(c + ui * r * 0.36, c + ui * r * 0.74)     # inner-knob index
        return
    if style in ("vfo", "plain"):
        _knurl_ring(p, c, r, angle, 64 if style == "vfo" else 30, "tooth")
        face = r * (0.85 if style == "vfo" else 0.82)
    else:
        _knurl_ring(p, c, r, angle, 11, "scallop")
        face = r * (0.68 if style == "dual" else 0.76)
    _face(p, c, face)
    a = math.radians(angle)
    u = QPointF(math.cos(a), math.sin(a))
    if style == "vfo":
        dc = c + u * face * 0.58
        dr = face * 0.34
        dg = QLinearGradient(dc - QPointF(dr, 0), dc + QPointF(dr, 0))
        dg.setColorAt(0, QColor("#a2a2a2"))
        dg.setColorAt(0.45, QColor("#606060"))
        dg.setColorAt(1, QColor("#050505"))
        p.setPen(QPen(QColor("#6a6a6a"), dr * 0.05))
        p.setBrush(dg)
        p.drawEllipse(dc, dr, dr)


def _round_pen(color: QColor, width: float) -> QPen:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return pen


def screw(p: QPainter, c: QPointF, r: float = 3.2) -> None:
    """Pan-head screw with a single horizontal slot (as on the K3/P3 bezels)."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#0a0a0a"))
    p.drawEllipse(c, r * 1.12, r * 1.12)
    g = QRadialGradient(c - QPointF(r * 0.35, r * 0.4), r * 1.4)
    g.setColorAt(0, QColor("#7a7a7a"))
    g.setColorAt(1, QColor("#2a2a2a"))
    p.setPen(QPen(QColor("#5c5c5c"), r * 0.12))
    p.setBrush(g)
    p.drawEllipse(c, r, r)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#111111"))
    p.drawRoundedRect(QRectF(c.x() - r * 0.78, c.y() - r * 0.13, r * 1.56, r * 0.26), r * 0.1, r * 0.1)


# --- segment displays ----------------------------------------------------------

SEG7 = {
    "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg",
    "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg",
    "A": "abcefg", "B": "cdefg", "b": "cdefg", "C": "adef", "c": "deg", "D": "bcdeg",
    "d": "bcdeg", "E": "adefg", "F": "aefg", "G": "acdef", "H": "bcefg", "h": "cefg",
    "I": "ef", "i": "c", "J": "bcde", "L": "def", "N": "ceg", "n": "ceg", "O": "abcdef",
    "o": "cdeg", "P": "abefg", "R": "eg", "r": "eg", "S": "acdfg", "T": "defg", "t": "defg",
    "U": "bcdef", "u": "cde", "Y": "bcdfg", "y": "bcdfg", "-": "g", "_": "d", "=": "dg",
    " ": "", "ĉ": "adeg", "ř": "aeg", "λ": "cefg", "▁": "d", "▂": "dg", "▄": "adg",
    "█": "abcdefg", "?": "abeg", "'": "f", '"': "bf",
}

# 14-segment font for VFO B (the K3 uses a 13-segment glass; close enough).
# a top, b/c right, d bottom, e/f left, g/G middle halves, h/j upper diagonals,
# i/l centre verticals, k/m lower diagonals.
SEG14 = {
    "0": "abcdef", "1": "bc", "2": "abdegG", "3": "abcdgG", "4": "bcfgG", "5": "acdfgG",
    "6": "acdefgG", "7": "abc", "8": "abcdefgG", "9": "abcdfgG",
    "A": "abcefgG", "B": "abcdGil", "C": "adef", "D": "abcdil", "E": "adefgG", "F": "aefgG",
    "G": "acdefG", "H": "bcefgG", "I": "adil", "J": "bcde", "K": "efgjm", "L": "def",
    "M": "bcefhj", "N": "bcefhm", "O": "abcdef", "P": "abefgG", "Q": "abcdefm", "R": "abefgGm",
    "S": "acdfgG", "T": "ail", "U": "bcdef", "V": "efjk", "W": "bcefkm", "X": "hjkm",
    "Y": "hjl", "Z": "adjk", "-": "gG", "+": "gGil", "/": "jk", "\\": "hm", "_": "d",
    "=": "dgG", "*": "gGhijklm", "<": "jm", ">": "hk", "(": "jm", ")": "hk", "'": "i",
    '"': "fi", "?": "abGl", " ": "",
    # DB placeholders for the K3's special symbols (lower case, per the K3 programmer's reference)
    "a": "hjil",        # antenna
    "b": "efgGb",       # mu
    "c": "abcdefjk",    # slashed zero (CW/RTTY decode shows 0 this way)
    "d": "bcdegG",      # lower-case d
    "e": "adhk",        # sigma
    "f": "gGjm",        # <-
    "g": "gGhk",        # ->
    "h": "bcef",        # II
    "i": "ef",          # left-justified 1
    "j": "dkmi",        # delta, large
    "k": "dkm",         # delta, small
    "l": "bc",          # right-justified 1
    "m": "abfi",        # superscript m
    "n": "cdel",        # lower-case w
}


def _seg7_polys(w: float, h: float, t: float) -> dict[str, QPolygonF]:
    g = t * 0.2
    hw = t / 2

    def hseg(x0: float, x1: float, y: float) -> QPolygonF:
        x0, x1 = x0 + g, x1 - g
        return QPolygonF([QPointF(x0, y), QPointF(x0 + hw, y - hw), QPointF(x1 - hw, y - hw),
                          QPointF(x1, y), QPointF(x1 - hw, y + hw), QPointF(x0 + hw, y + hw)])

    def vseg(x: float, y0: float, y1: float) -> QPolygonF:
        y0, y1 = y0 + g, y1 - g
        return QPolygonF([QPointF(x, y0), QPointF(x + hw, y0 + hw), QPointF(x + hw, y1 - hw),
                          QPointF(x, y1), QPointF(x - hw, y1 - hw), QPointF(x - hw, y0 + hw)])

    l, r, top, mid, bot = hw, w - hw, hw, h / 2, h - hw
    return {"a": hseg(l, r, top), "b": vseg(r, top, mid), "c": vseg(r, mid, bot),
            "d": hseg(l, r, bot), "e": vseg(l, mid, bot), "f": vseg(l, top, mid), "g": hseg(l, r, mid)}


def _seg14_polys(w: float, h: float, t: float) -> dict[str, QPolygonF]:
    polys = _seg7_polys(w, h, t)
    g7 = polys.pop("g")
    pts = [g7.at(i) for i in range(g7.size())]
    mx = w / 2
    gap = t * 0.2
    left = QPolygonF([QPointF(min(p.x(), mx - gap), p.y()) for p in pts])
    right = QPolygonF([QPointF(max(p.x(), mx + gap), p.y()) for p in pts])
    polys["g"], polys["G"] = left, right
    hw = t * 0.42
    top, mid, bot = t, h / 2, h - t
    l, r = t, w - t

    def bar(x0, y0, x1, y1) -> QPolygonF:
        dx, dy = x1 - x0, y1 - y0
        n = math.hypot(dx, dy) or 1
        ox, oy = -dy / n * hw, dx / n * hw
        sx, sy = dx / n * gap * 1.5, dy / n * gap * 1.5
        a, b = QPointF(x0 + sx, y0 + sy), QPointF(x1 - sx, y1 - sy)
        return QPolygonF([a + QPointF(ox, oy), b + QPointF(ox, oy), b - QPointF(ox, oy), a - QPointF(ox, oy)])

    polys.update({
        "h": bar(l, top, mx, mid), "i": bar(mx, top, mx, mid), "j": bar(r, top, mx, mid),
        "k": bar(mx, mid, l, bot), "l": bar(mx, mid, mx, bot), "m": bar(mx, mid, r, bot),
    })
    return polys


_POLY_CACHE: dict[tuple, dict[str, QPolygonF]] = {}


def seg_cells(p: QPainter, r: QRectF, cells: list[tuple[str, bool]], n: int, on: QColor, ghost: QColor,
              fourteen: bool = False, skew: float = 0.08, weight: float = 0.17,
              colons: set[int] | None = None) -> None:
    """Draw n segment cells in rect r. cells: (glyph, decimal point to the LEFT of the cell)."""
    pitch = r.width() / n
    cw, ch = pitch * (0.74 if not fourteen else 0.78), r.height()
    t = cw * weight
    key_ = (round(cw, 2), round(ch, 2), round(t, 3), fourteen)
    polys = _POLY_CACHE.get(key_)
    if polys is None:
        polys = (_seg14_polys if fourteen else _seg7_polys)(cw, ch, t)
        _POLY_CACHE[key_] = polys
    table = SEG14 if fourteen else SEG7
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(n):
        glyph, dp = cells[i] if i < len(cells) else (" ", False)
        lit = table.get(glyph, table.get(glyph.upper(), ""))
        x0 = r.left() + i * pitch + (pitch - cw) / 2
        tr = QTransform().translate(x0 + skew * ch, r.top()).shear(-skew, 0)
        for name, poly in polys.items():
            seg_on = (name in lit) if fourteen else (name in lit)
            p.setBrush(on if seg_on else ghost)
            p.drawPolygon(tr.map(poly))
        dpc = tr.map(QPointF(-(pitch - cw) / 2, ch - t * 0.5))
        p.setBrush(on if dp else ghost)
        p.drawEllipse(dpc, t * 0.6, t * 0.6)
        if colons is not None and i in colons:
            for fy in (0.3, 0.72):
                cc = tr.map(QPointF(-(pitch - cw) / 2, ch * fy))
                p.setBrush(on)
                p.drawEllipse(cc, t * 0.5, t * 0.5)
