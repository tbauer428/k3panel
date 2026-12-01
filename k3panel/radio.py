"""Radio controller: connection handshake, polling, state, and outgoing commands."""
from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from . import protocol as P
from .transport import SimTransport, SerialTransport, SIM_PORT, Transport

# Polled every fast tick: TX state, display text and bargraph.
FAST_POLL = ("TQ;", "DS;", "DB;", "BG;")   # TQ first: TX LED follows PTT within one tick
# Round-robin poll of everything else (AI2 pushes most of it anyway).
SLOW_POLL = (
    "IF;", "IC;", "MN;", "FA;", "FB;", "MD;", "MD$;", "BW;", "BW$;", "IS;", "AG;", "RG;",
    "PC;", "MG;", "KS;", "CP;", "GT;", "NB;", "NL;", "PA;", "RA;", "AN;", "AR;", "LK;",
    "FT;", "RT;", "XT;", "RO;", "VX;", "SQ;", "ML;", "XF;", "FI;", "LN;", "SB;", "DT;",
    "TM;", "CW;", "BN;", "SW;", "AG$;", "RG$;", "SQ$;", "PA$;", "RA$;", "NB$;", "XF$;", "LK$;",
)
POLL_PREFIXES = ("TQ", "DS", "DB", "BG", "SW")

FAST_MS = 200
SLOW_PER_TICK = 3
FLUSH_MS = 40          # coalescing window for continuous controls (knobs)
HOLD_S = 0.7           # ignore stale radio reports for a field after we set it
HANDSHAKE_MS = 1500

RANGES: dict[str, tuple[int, int]] = {
    "af": (0, 255), "af_b": (0, 255), "rf": (0, 250), "rf_b": (0, 250),
    "power": (0, 110), "mic": (0, 60), "comp": (0, 40), "keyer_wpm": (8, 50),
    "squelch": (0, 29), "mon": (0, 60), "bw": (50, 9990), "bw_b": (50, 9990),
    "shift": (0, 9998), "rit_offset": (-9999, 9999),
    "vfo_a": (100_000, 99_999_999_999), "vfo_b": (100_000, 99_999_999_999),
}


class Radio(QObject):
    updated = Signal(dict)              # field -> new value (only changed/received fields)
    connectionChanged = Signal(bool, str)
    traffic = Signal(str, str, bool)    # direction ('>' or '<'), text, is_poll

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.state: dict[str, Any] = {}
        self.connected = False
        self._t: Transport | None = None
        self._framer = P.Framer()
        self._holds: dict[str, float] = {}
        self._pending: dict[str, str] = {}
        self._orig: dict[str, int] = {}
        self._handshaking = False
        self._slow_i = 0

        self._fast = QTimer(self, interval=FAST_MS, timeout=self._poll)
        self._flush = QTimer(self, interval=FLUSH_MS, singleShot=True, timeout=self._flush_pending)
        self._hs_timer = QTimer(self, interval=HANDSHAKE_MS, singleShot=True,
                                timeout=self._handshake_timeout)

    # -- connection ----------------------------------------------------------
    def open(self, port: str, baud: int = 38400) -> None:
        self.close()
        t: Transport = SimTransport(self) if port == SIM_PORT else SerialTransport(port, baud, self)
        t.received.connect(self._on_bytes)
        t.error.connect(self._on_error)
        if not t.open():
            t.deleteLater()
            return
        self._t = t
        self._framer = P.Framer()
        self.state.clear()
        self._orig.clear()
        self._handshaking = True
        self._write("AI;K3;ID;OM;RVM;RVD;")
        self._hs_timer.start()

    def close(self) -> None:
        if self._t is None:
            return
        self._fast.stop()
        self._flush.stop()
        self._hs_timer.stop()
        self._flush_pending()
        if self.connected and self._orig:
            # Put the radio's meta-modes back the way we found them.
            self._write(f"AI{self._orig.get('ai', 0)};K3{self._orig.get('k3mode', 0)};")
            self._t.flush(300)
        self._t.close()
        self._t.deleteLater()
        self._t = None
        was = self.connected
        self.connected = False
        self._handshaking = False
        if was:
            self.connectionChanged.emit(False, "Disconnected")

    def _on_error(self, msg: str) -> None:
        self.close()
        self.connectionChanged.emit(False, msg)

    def _handshake_timeout(self) -> None:
        if self._handshaking:
            self.close()
            self.connectionChanged.emit(
                False, "No response from radio. Check the port, baud rate (CONFIG:RS232) and cable.")

    def _finish_handshake(self) -> None:
        self._handshaking = False
        self._hs_timer.stop()
        self._orig = {"ai": self.state.get("ai", 0), "k3mode": self.state.get("k3mode", 0)}
        self.connected = True
        self._write("K31;AI2;" + "".join(SLOW_POLL) + "".join(FAST_POLL))
        self._fast.start()
        self.connectionChanged.emit(True, self._t.describe() if self._t else "")

    # -- I/O -----------------------------------------------------------------
    def _write(self, text: str, poll: bool = False) -> None:
        if self._t is None:
            return
        self._t.write(text.encode("latin-1"))
        self.traffic.emit(">", text, poll)

    def send(self, text: str) -> None:
        """Send raw command(s); a missing trailing ';' is added."""
        text = text.strip()
        if text and not text.endswith(";"):
            text += ";"
        if text:
            self._write(text)

    def _on_bytes(self, data: bytes) -> None:
        for raw in self._framer.feed(data):
            self.traffic.emit("<", raw + ";", raw[:2] in POLL_PREFIXES)
            upd = P.parse(raw)
            if not upd:
                continue
            now = time.monotonic()
            upd = {k: v for k, v in upd.items() if self._holds.get(k, 0) <= now}
            if not upd:
                continue
            self.state.update(upd)
            self.updated.emit(upd)
            if self._handshaking and {"id", "ai", "k3mode"} <= self.state.keys():
                self._finish_handshake()

    def _poll(self) -> None:
        if self._t is None or self._t.backlog() > 64:
            return
        cmds = list(FAST_POLL)
        if self.state.get("tx"):
            cmds.append("SW;")       # SWR only changes while transmitting; keep the meter live then
        for _ in range(SLOW_PER_TICK):
            cmds.append(SLOW_POLL[self._slow_i])
            self._slow_i = (self._slow_i + 1) % len(SLOW_POLL)
        self._write("".join(cmds), poll=True)

    # -- local state changes ---------------------------------------------------
    def _apply_local(self, upd: dict[str, Any], hold: float = HOLD_S) -> None:
        until = time.monotonic() + hold
        for k in upd:
            self._holds[k] = until
        self.state.update(upd)
        self.updated.emit(upd)

    def _flush_pending(self) -> None:
        if self._pending:
            self._write("".join(self._pending.values()))
            self._pending.clear()

    def set(self, field: str, value: Any, coalesce: bool = True) -> None:
        """Set a parameter: update local state immediately, send (coalesced) to the radio."""
        if field in RANGES:
            lo, hi = RANGES[field]
            value = max(lo, min(int(value), hi))
        if field == "power" and "P" not in self.state.get("options", {"P"}):
            value = min(value, 12)
        upd: dict[str, Any] = {field: value}
        if field == "vfo_a" and P.cells_look_like_freq(self.state.get("ds", [])):
            fine = self.state["ds"][-1][0].isdigit()
            upd["ds"] = P.freq_cells(value, fine)
        self._apply_local(upd)
        self._pending[field] = P.fmt_set(field, value)
        if not coalesce:
            self._flush_pending()
        elif not self._flush.isActive():
            self._flush.start()

    def nudge(self, field: str, delta: int) -> None:
        cur = self.state.get(field, 0)
        new = cur + delta
        if field in RANGES:
            lo, hi = RANGES[field]
            new = max(lo, min(new, hi))
        if new != cur:          # at a hard stop: nothing to send
            self.set(field, new)

    # -- front-panel emulation -----------------------------------------------
    def tap(self, code: int) -> None:
        self._flush_pending()
        self._write(f"SWT{code:02d};")

    def hold(self, code: int) -> None:
        self._flush_pending()
        self._write(f"SWH{code:02d};")

    def vfo_a_shows_freq(self) -> bool:
        return P.cells_look_like_freq(self.state.get("ds", []))

    def vfo_b_shows_freq(self) -> bool:
        db = self.state.get("db", "")
        stripped = db.replace(".", "").strip()
        return bool(db) and stripped.isdigit() and db.count(".") == 2

    def tune_a(self, steps: int, step_hz: int) -> None:
        """VFO A knob. Tunes the frequency, or adjusts whatever VFO A is showing (menus etc.)."""
        if not steps:
            return
        if not self.vfo_a_shows_freq() and "ds" in self.state:
            self._flush_pending()
            self._write(("UP;" if steps > 0 else "DN;") * min(abs(steps), 10))
            return
        if self.state.get("lock"):
            return
        base = self.state.get("vfo_a", 0)
        self.set("vfo_a", base - base % step_hz + steps * step_hz if step_hz > 1 else base + steps)

    def tune_b(self, steps: int, step_hz: int) -> None:
        if not steps:
            return
        if not self.vfo_b_shows_freq() and "db" in self.state:
            self._flush_pending()
            self._write(("UPB;" if steps > 0 else "DNB;") * min(abs(steps), 10))
            return
        if self.state.get("lock_b"):
            return
        base = self.state.get("vfo_b", 0)
        self.set("vfo_b", base - base % step_hz + steps * step_hz if step_hz > 1 else base + steps)

    def emergency_rx(self) -> None:
        self._pending.clear()
        self._write("RX;")
