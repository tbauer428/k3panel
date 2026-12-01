"""Panadapter controller: SDR source -> spectrum/waterfall frames, plus P3-style settings.

Talks to the K3 only through the Radio object (state for IF mapping, set() for QSY),
so it works the same in-process with K3 Panel or standalone with its own connection.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np
from PySide6.QtCore import QObject, QSettings, QTimer, Signal

from ..radio import Radio
from . import dsp
from .sources import IqSource, SdrplaySource, SimSource, SourceConfig

SPANS = [2_000, 5_000, 10_000, 20_000, 30_000, 50_000, 75_000, 100_000, 150_000, 200_000]
WF_ROWS = 400
FRAME_MS = 40


def _palette() -> np.ndarray:
    """P3-like waterfall palette: black/navy -> blue -> cyan -> green -> yellow -> red -> white."""
    anchors = [(0.0, (0, 0, 18)), (0.18, (0, 0, 120)), (0.38, (0, 90, 255)), (0.52, (0, 220, 220)),
               (0.64, (0, 230, 60)), (0.76, (255, 255, 0)), (0.9, (255, 40, 0)), (1.0, (255, 255, 255))]
    xs = np.linspace(0, 1, 256)
    rgb = np.zeros((256, 3))
    for c in range(3):
        rgb[:, c] = np.interp(xs, [a[0] for a in anchors], [a[1][c] for a in anchors])
    rgb = rgb.astype(np.uint32)
    return (0xFF000000 | (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]).astype(np.uint32)


PALETTE = _palette()


@dataclass
class MenuItem:
    name: str
    value: Callable[[], str]
    adjust: Callable[[int], None]


class Panadapter(QObject):
    frame = Signal()
    changed = Signal()

    def __init__(self, radio: Radio, settings: QSettings | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.radio = radio
        self.settings = settings or QSettings("k3panel", "k3panel")
        st = self.settings
        g = lambda k, d, t=float: t(st.value(f"p3/{k}", d))  # noqa: E731
        self.source_kind = str(st.value("p3/source", "rsp"))     # 'rsp' | 'sim'
        self.cfg = SourceConfig(lna_state=g("lna", 3, int), if_gain_red=g("ifgr", 40, int),
                                agc=str(st.value("p3/agc", "false")) == "true", ppm=g("ppm", 0.0))
        self.span = g("span", 50_000, int)
        self.ref_db = g("ref", -125.0)        # level at the bottom of the display
        self.scale_db = g("scale", 60.0)      # dB from bottom to top
        self.avg = g("avg", 4, int)           # 0 = off
        self.freq_cal = g("fcal", 0.0)
        self.level_cal = g("lcal", 0.0)
        self.invert = str(st.value("p3/invert", "auto"))
        self.wf_frac = g("wf", 0.5)
        self.waterfall = str(st.value("p3/wf_on", "true")) == "true"
        self.peak_hold = str(st.value("p3/peak", "false")) == "true"
        self.tracking = str(st.value("p3/track", "true")) == "true"
        self.labels = str(st.value("p3/labels", "true")) == "true"
        self.center_offset = 0.0
        self.fixed_center = 0.0
        self.freeze = False

        # interaction state (P3 semantics)
        self.active: str | None = None       # param being adjusted by SELECT
        self.markers: dict[str, float | None] = {"A": None, "B": None}
        self.marker_sel: str | None = None
        self.last_qsy: float | None = None
        self.menu_open = False
        self.menu_index = 0
        self.menu_edit = False
        self.message = ""
        self._msg_until = 0.0

        self.source: IqSource | None = None
        self.columns = 600
        self.trace: np.ndarray | None = None
        self.peak: np.ndarray | None = None
        self.wf = np.zeros((WF_ROWS, self.columns), np.uint32)
        self._wf_left: float | None = None
        self._wf_hz_px = 0.0
        self.mapping: dsp.IfMapping | None = None
        self.rf_left = self.rf_right = 0.0
        self.menu = self._build_menu()

        self._timer = QTimer(self, interval=FRAME_MS, timeout=self._tick)
        self._timer.start()

    # -- persistence ---------------------------------------------------------------
    def save(self) -> None:
        st = self.settings
        for k, v in (("source", self.source_kind), ("lna", self.cfg.lna_state), ("ifgr", self.cfg.if_gain_red),
                     ("agc", str(self.cfg.agc).lower()), ("ppm", self.cfg.ppm), ("span", self.span),
                     ("ref", self.ref_db), ("scale", self.scale_db), ("avg", self.avg), ("fcal", self.freq_cal),
                     ("lcal", self.level_cal), ("invert", self.invert), ("wf", self.wf_frac),
                     ("wf_on", str(self.waterfall).lower()), ("peak", str(self.peak_hold).lower()),
                     ("track", str(self.tracking).lower()), ("labels", str(self.labels).lower())):
            st.setValue(f"p3/{k}", v)

    # -- source control ------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return bool(self.source and self.source.running)

    def power(self, on: bool | None = None) -> None:
        on = (not self.running) if on is None else on
        if not on:
            if self.source:
                self.source.stop()
            self.source = None
            self.flash("SDR off")
            self.changed.emit()
            return
        try:
            if self.source_kind == "sim":
                self.source = SimSource(self.cfg, self._rf_to_bb)
            else:
                self.source = SdrplaySource(self.cfg)
            self.source.start()
            self.flash(f"{getattr(self.source, 'device_name', '')}".strip() or "SDR on")
        except Exception as e:  # noqa: BLE001 - surface any driver error on screen
            self.source = None
            self.flash(str(e), 6)
        self.trace = self.peak = None
        self.changed.emit()

    def close(self) -> None:
        self.save()
        if self.source:
            self.source.stop()
            self.source = None

    def _rf_to_bb(self, rf: float) -> float | None:
        m = self.mapping
        return None if m is None else float(m.rf_to_bb(rf))

    def flash(self, msg: str, seconds: float = 2.5) -> None:
        self.message = msg
        self._msg_until = time.monotonic() + seconds

    def current_message(self) -> str:
        return self.message if time.monotonic() < self._msg_until else ""

    # -- geometry ----------------------------------------------------------------------
    def center(self) -> float:
        if self.tracking:
            return dsp.rx_frequency(self.radio.state) + self.center_offset
        return self.fixed_center or dsp.rx_frequency(self.radio.state)

    def set_columns(self, n: int) -> None:
        n = max(64, int(n))
        if n != self.columns:
            self.columns = n
            self.wf = np.zeros((WF_ROWS, n), np.uint32)
            self._wf_left = None
            self.trace = self.peak = None

    def x_to_rf(self, frac: float) -> float:
        return self.rf_left + frac * (self.rf_right - self.rf_left)

    def rf_to_x(self, rf: float) -> float:
        return (rf - self.rf_left) / max(1.0, self.rf_right - self.rf_left)

    # -- frame production -------------------------------------------------------------------
    def _tick(self) -> None:
        s = self.radio.state
        self.mapping = dsp.IfMapping.from_state(s, self.cfg.lo_hz, self.freq_cal, self.invert)
        c = self.center()
        self.rf_left, self.rf_right = c - self.span / 2, c + self.span / 2
        if not self.running or self.freeze:
            self.frame.emit()
            return
        rate = self.source.rate
        n = dsp.fft_size_for(rate, self.span, self.columns)
        iq = self.source.ring.latest(n)
        if iq is None:
            self.frame.emit()
            return
        p = dsp.power_spectrum_db(iq) + np.float32(self.level_cal)
        cols = dsp.bin_to_columns(p, rate, self.mapping, self.rf_left, self.rf_right, self.columns)
        floor = self.ref_db - 10
        cols = np.where(np.isnan(cols), floor, cols)
        if self.trace is None or len(self.trace) != len(cols) or self.avg == 0:
            self.trace = cols
        else:
            a = 1.0 / (1 + self.avg * 0.6)
            self.trace = self.trace + (cols - self.trace) * a
        if self.peak_hold:
            self.peak = self.trace.copy() if self.peak is None or len(self.peak) != len(cols) \
                else np.maximum(self.peak - 0.15, self.trace)
        else:
            self.peak = None
        self._push_waterfall(cols)
        self.frame.emit()

    def _push_waterfall(self, cols: np.ndarray) -> None:
        hz_px = (self.rf_right - self.rf_left) / self.columns
        if self._wf_left is not None and abs(hz_px - self._wf_hz_px) < 1e-6:
            shift = int(round((self.rf_left - self._wf_left) / hz_px))
            if shift:
                if abs(shift) >= self.columns:
                    self.wf[:] = PALETTE[0]
                else:
                    self.wf = np.roll(self.wf, -shift, axis=1)
                    if shift > 0:
                        self.wf[:, -shift:] = PALETTE[0]
                    else:
                        self.wf[:, :-shift] = PALETTE[0]
                self._wf_left += shift * hz_px
        else:
            self.wf[:] = PALETTE[0]
            self._wf_left = self.rf_left
            self._wf_hz_px = hz_px
        idx = np.clip((cols - self.ref_db) / max(5.0, self.scale_db) * 255, 0, 255).astype(np.uint8)
        self.wf[1:] = self.wf[:-1]
        self.wf[0] = PALETTE[idx]

    # -- P3 controls ---------------------------------------------------------------------------
    def select(self, name: str | None) -> None:
        """Make a parameter the SELECT knob's target (tapping the same key again de-selects)."""
        self.active = None if self.active == name else name
        self.changed.emit()

    def active_text(self) -> str:
        a = self.active
        if a == "span":
            return f"Span: {self.span / 1000:g} kHz"
        if a == "ref":
            return f"Ref Lvl: {self.ref_db:.0f} dB"
        if a == "scale":
            return f"Scale dB: {self.scale_db:.0f}"
        if a == "center":
            return f"Center: {self.center() / 1000:,.2f}" + ("" if self.tracking else " (fixed)")
        if a == "avg":
            return f"Average: {self.avg or 'off'}"
        if a in ("mkrA", "mkrB"):
            m = self.markers[a[-1]]
            return f"Mkr {a[-1]}: {m / 1000:,.2f}" if m else ""
        return ""

    def turn(self, steps: int) -> None:
        a = self.active
        if self.menu_open:
            if self.menu_edit:
                self.menu[self.menu_index].adjust(steps)
            else:
                self.menu_index = max(0, min(len(self.menu) - 1, self.menu_index + steps))
        elif a == "span":
            i = min(range(len(SPANS)), key=lambda k: abs(SPANS[k] - self.span))
            self.span = SPANS[max(0, min(len(SPANS) - 1, i + steps))]
        elif a == "ref":
            self.ref_db += steps
        elif a == "scale":
            self.scale_db = max(10.0, min(100.0, self.scale_db + 5 * steps))
        elif a == "center":
            d = steps * self.span / 50
            if self.tracking:
                self.center_offset += d
            else:
                self.fixed_center = self.center() + d
        elif a == "avg":
            self.avg = max(0, min(20, self.avg + steps))
        elif a in ("mkrA", "mkrB"):
            k = a[-1]
            m = self.markers[k] or self.center()
            step = max(10.0, round(self.span / 200, -1))
            self.markers[k] = round((m + steps * step) / 10) * 10
        self.changed.emit()

    def tap_select(self) -> None:
        if self.menu_open:
            self.menu_edit = not self.menu_edit
        elif self.active in ("mkrA", "mkrB"):
            self.qsy(self.active[-1])
        self.changed.emit()

    def hold_select(self) -> None:
        """Undo the last QSY."""
        if self.last_qsy is not None:
            self.radio.set("vfo_a", self.last_qsy, coalesce=False)
            self.last_qsy = None
            self.flash("QSY undone")

    def marker(self, k: str, hold: bool) -> None:
        key = f"mkr{k}"
        if self.active == key:          # tap/hold again while selected: marker off
            self.markers[k] = None
            self.active = None
        else:
            if self.markers[k] is None or not (self.rf_left <= self.markers[k] <= self.rf_right):
                self.markers[k] = round(self.center() / 10) * 10
            self.active = key
        self.changed.emit()

    def qsy(self, k: str) -> None:
        m = self.markers.get(k)
        if m is None:
            return
        if k == "A":
            self.last_qsy = self.radio.state.get("vfo_a")
            ofs = self.radio.state.get("rit_offset", 0) if self.radio.state.get("rit") else 0
            self.radio.set("vfo_a", m - ofs, coalesce=False)
        else:
            self.radio.set("vfo_b", m, coalesce=False)

    def click_tune(self, frac: float, vfo: str, step: int) -> None:
        """Click-to-tune on the spectrum/waterfall (P3SVGA-style mouse QSY)."""
        rf = self.x_to_rf(frac)
        rf = round(rf / step) * step
        if vfo == "a":
            self.last_qsy = self.radio.state.get("vfo_a")
            ofs = self.radio.state.get("rit_offset", 0) if self.radio.state.get("rit") else 0
            self.radio.set("vfo_a", rf - ofs, coalesce=False)
        else:
            self.radio.set("vfo_b", rf, coalesce=False)

    def recenter(self) -> None:
        self.center_offset = 0.0
        self.fixed_center = dsp.rx_frequency(self.radio.state)
        self.changed.emit()

    def toggle(self, what: str) -> None:
        if what == "waterfall":
            self.waterfall = not self.waterfall
        elif what == "peak":
            self.peak_hold = not self.peak_hold
        elif what == "freeze":
            self.freeze = not self.freeze
        elif what == "tracking":
            if self.tracking:
                self.fixed_center = self.center()
            else:
                self.center_offset = 0.0
            self.tracking = not self.tracking
        elif what == "labels":
            self.labels = not self.labels
        elif what == "menu":
            self.menu_open = not self.menu_open
            self.menu_edit = False
            self.active = None
        self.changed.emit()

    def auto_ref(self) -> None:
        if self.trace is not None:
            self.ref_db = float(np.round(np.percentile(self.trace, 20) - 6))
            self.flash(f"Ref Lvl: {self.ref_db:.0f} dB")
            self.changed.emit()

    def clear(self) -> None:
        self.wf[:] = PALETTE[0]
        self.peak = None
        self.changed.emit()

    def step_span(self, d: int) -> None:
        self.active = "span"
        self.turn(d)
        self.active = None
        self.flash(f"Span: {self.span / 1000:g} kHz")

    # -- function keys (tap = FN1-4, hold = FN5-8) --------------------------------------------
    def fn_labels(self) -> list[str]:
        return ["Peak", "Fixed" if self.tracking else "Track", "Freeze", "AutoRef",
                "Span−", "Span+", "Clear", "Wfall"]

    def fn(self, n: int) -> None:
        actions = [lambda: self.toggle("peak"), lambda: self.toggle("tracking"),
                   lambda: self.toggle("freeze"), self.auto_ref,
                   lambda: self.step_span(-1), lambda: self.step_span(+1), self.clear,
                   self._cycle_wf]
        actions[n - 1]()
        self.changed.emit()

    def _cycle_wf(self) -> None:
        steps = [0.3, 0.5, 0.7]
        i = min(range(3), key=lambda k: abs(steps[k] - self.wf_frac))
        self.wf_frac = steps[(i + 1) % 3]

    # -- on-screen menu -----------------------------------------------------------------------
    def _build_menu(self) -> list[MenuItem]:
        def src_adj(_n: int) -> None:
            was = self.running
            self.power(False)
            self.source_kind = "sim" if self.source_kind == "rsp" else "rsp"
            if was:
                self.power(True)

        def gain(lna: int | None = None, gr: int | None = None, agc: bool | None = None) -> None:
            c = self.cfg
            c.lna_state = max(0, min(9, c.lna_state if lna is None else lna))
            c.if_gain_red = max(20, min(59, c.if_gain_red if gr is None else gr))
            c.agc = c.agc if agc is None else agc
            if self.source:
                try:
                    self.source.set_gain(c.lna_state, c.if_gain_red, c.agc)
                except Exception as e:  # noqa: BLE001
                    self.flash(str(e), 5)

        inv = ["auto", "inverted", "normal"]
        return [
            MenuItem("SDR Source", lambda: "RSP (SDRplay)" if self.source_kind == "rsp" else "Simulator", src_adj),
            MenuItem("LNA State", lambda: str(self.cfg.lna_state), lambda n: gain(lna=self.cfg.lna_state + n)),
            MenuItem("IF Gain Red", lambda: f"{self.cfg.if_gain_red} dB", lambda n: gain(gr=self.cfg.if_gain_red + n)),
            MenuItem("SDR AGC", lambda: "On" if self.cfg.agc else "Off", lambda n: gain(agc=not self.cfg.agc)),
            MenuItem("IF Invert", lambda: self.invert.capitalize(),
                     lambda n: setattr(self, "invert", inv[(inv.index(self.invert) + n) % 3])),
            MenuItem("Freq Cal", lambda: f"{self.freq_cal:+.0f} Hz",
                     lambda n: setattr(self, "freq_cal", self.freq_cal + 10 * n)),
            MenuItem("Level Cal", lambda: f"{self.level_cal:+.0f} dB",
                     lambda n: setattr(self, "level_cal", self.level_cal + n)),
            MenuItem("Average", lambda: str(self.avg or "Off"),
                     lambda n: setattr(self, "avg", max(0, min(20, self.avg + n)))),
            MenuItem("Wfall Ht", lambda: f"{self.wf_frac * 100:.0f}%",
                     lambda n: setattr(self, "wf_frac", max(0.2, min(0.8, self.wf_frac + 0.05 * n)))),
            MenuItem("Peak Hold", lambda: "On" if self.peak_hold else "Off", lambda n: self.toggle("peak")),
            MenuItem("Tracking", lambda: "Track VFO A" if self.tracking else "Fixed",
                     lambda n: self.toggle("tracking")),
            MenuItem("Fn Labels", lambda: "On" if self.labels else "Off", lambda n: self.toggle("labels")),
        ]

    def status(self) -> dict[str, Any]:
        src = self.source
        return {"running": self.running, "overload": bool(src and src.overload),
                "error": (src.error if src else ""), "name": getattr(src, "device_name", "")}
