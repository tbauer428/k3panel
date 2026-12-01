"""Panadapter maths: K3 IF <-> RF mapping, FFT, and per-pixel spectrum binning."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

NOMINAL_IF = 8_215_000.0
SIX_METRES = 10  # K3 band number; the only band whose IF is not inverted


def passband_offset(state: dict[str, Any]) -> float:
    """RF offset of the passband centre from VFO A's displayed frequency."""
    mode = state.get("mode", 2)
    shift = state.get("shift", 1500)
    if mode in (2, 6):            # USB, DATA (normal = upper sideband)
        return shift
    if mode in (1, 9):            # LSB, DATA-REV
        return -shift
    if mode in (3, 7):            # CW: passband centres on the signal at the pitch
        return (shift - state.get("pitch", shift)) * (1 if mode == 3 else -1)
    return 0.0                    # AM / FM


def rx_frequency(state: dict[str, Any]) -> float:
    f = state.get("vfo_a", 0)
    if state.get("rit"):
        f += state.get("rit_offset", 0)
    return f


@dataclass
class IfMapping:
    """Linear map between the SDR's baseband and the K3's RF, through the K3 IF."""
    lo_hz: float            # SDR tuned frequency (IF)
    if_center: float        # K3 IF passband centre (FI command)
    rf_center: float        # RF of the passband centre
    inverted: bool

    @property
    def sign(self) -> float:
        return -1.0 if self.inverted else 1.0

    def bb_to_rf(self, bb):
        return self.rf_center + self.sign * (self.lo_hz + bb - self.if_center)

    def rf_to_bb(self, rf):
        return self.if_center + self.sign * (rf - self.rf_center) - self.lo_hz

    @classmethod
    def from_state(cls, state: dict[str, Any], lo_hz: float, freq_cal: float = 0.0,
                   invert: str = "auto") -> "IfMapping":
        if invert == "auto":
            inverted = state.get("band", 5) != SIX_METRES
        else:
            inverted = invert == "inverted"
        if_center = state.get("if_center", NOMINAL_IF) + freq_cal
        rf_center = rx_frequency(state) + passband_offset(state)
        return cls(lo_hz, if_center, rf_center, inverted)


_WINDOWS: dict[int, np.ndarray] = {}


def bh_window(n: int) -> np.ndarray:
    w = _WINDOWS.get(n)
    if w is None:
        k = np.arange(n)
        a = (0.35875, 0.48829, 0.14128, 0.01168)
        w = (a[0] - a[1] * np.cos(2 * np.pi * k / (n - 1)) + a[2] * np.cos(4 * np.pi * k / (n - 1))
             - a[3] * np.cos(6 * np.pi * k / (n - 1))).astype(np.float32)
        _WINDOWS[n] = w
    return w


def fft_size_for(rate: float, span: float, columns: int, max_n: int = 1 << 18) -> int:
    """Smallest power of two giving about one bin per pixel (or better)."""
    want = rate * columns / max(span, 1)
    n = 1 << max(10, int(np.ceil(np.log2(want))))
    return int(min(n, max_n))


def power_spectrum_db(iq: np.ndarray) -> np.ndarray:
    """fftshifted power spectrum in dBFS (full-scale tone = 0 dB)."""
    w = bh_window(len(iq))
    X = np.fft.fftshift(np.fft.fft(iq * w))
    p = (X.real ** 2 + X.imag ** 2) / (w.sum() ** 2)
    return 10 * np.log10(p + 1e-20).astype(np.float32)


def bin_to_columns(power_db: np.ndarray, rate: float, mapping: IfMapping,
                   rf_left: float, rf_right: float, columns: int) -> np.ndarray:
    """Peak-detect the spectrum into `columns` pixels spanning rf_left..rf_right.

    Columns outside the SDR's coverage come back as NaN.
    """
    n = len(power_db)
    edges_rf = np.linspace(rf_left, rf_right, columns + 1)
    edges_bb = mapping.rf_to_bb(edges_rf)
    pos = (edges_bb + rate / 2) / rate * n          # fractional bin index of each edge
    flip = pos[0] > pos[-1]
    if flip:
        pos = pos[::-1]
    lo = np.floor(pos[:-1]).astype(np.int64)
    hi = np.maximum(np.ceil(pos[1:]).astype(np.int64), lo + 1)
    valid = (lo >= 0) & (hi <= n)
    lo_c = np.clip(lo, 0, n - 1)
    hi_c = np.clip(hi, 1, n)
    # max over [lo, hi) for each column via reduceat on interleaved indices
    idx = np.empty(2 * columns, np.int64)
    idx[0::2] = lo_c
    idx[1::2] = hi_c
    if idx[-1] >= n:
        ext = np.append(power_db, power_db[-1])
        out = np.maximum.reduceat(ext, idx)[0::2]
    else:
        out = np.maximum.reduceat(power_db, idx)[0::2]
    out = out.astype(np.float32)
    out[~valid] = np.nan
    return out[::-1] if flip else out
