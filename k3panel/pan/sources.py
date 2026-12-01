"""IQ sample sources for the panadapter: SDRplay RSP (via the API) and a simulator.

Sources run on their own thread and write into an IqRing; the GUI pulls the most
recent samples at display rate.
"""
from __future__ import annotations

import ctypes as C
import threading
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import sdrplay as S


class IqRing:
    """Fixed-size ring of complex64 samples; thread-safe writes, snapshot reads."""

    def __init__(self, size: int = 1 << 19) -> None:
        self._buf = np.zeros(size, np.complex64)
        self._w = 0
        self._total = 0
        self._lock = threading.Lock()

    def write(self, x: np.ndarray) -> None:
        n = len(x)
        size = len(self._buf)
        if n >= size:
            x, n = x[-size:], size
        with self._lock:
            end = self._w + n
            if end <= size:
                self._buf[self._w:end] = x
            else:
                k = size - self._w
                self._buf[self._w:] = x[:k]
                self._buf[: n - k] = x[k:]
            self._w = end % size
            self._total += n

    @property
    def total(self) -> int:
        return self._total

    def latest(self, n: int) -> np.ndarray | None:
        size = len(self._buf)
        n = min(n, size)
        with self._lock:
            if self._total < n:
                return None
            start = (self._w - n) % size
            if start + n <= size:
                return self._buf[start:start + n].copy()
            return np.concatenate((self._buf[start:], self._buf[: (start + n) % size]))


@dataclass
class SourceConfig:
    lo_hz: float = 8_065_000.0     # SDR centre; panadapter IF window sits above it (no DC spike)
    fs_hz: float = 2_000_000.0     # ADC rate
    decimation: int = 2            # -> 1 MS/s complex
    bw_khz: int = S.BW_0_600
    lna_state: int = 3
    if_gain_red: int = 40          # gRdB, 20..59
    agc: bool = False
    ppm: float = 0.0

    @property
    def rate(self) -> float:
        return self.fs_hz / max(1, self.decimation)


class IqSource:
    name = "source"

    def __init__(self, cfg: SourceConfig) -> None:
        self.cfg = cfg
        self.ring = IqRing()
        self.running = False
        self.error: str = ""
        self.overload = False

    @property
    def rate(self) -> float:
        return self.cfg.rate

    def start(self) -> None: raise NotImplementedError
    def stop(self) -> None: raise NotImplementedError
    def set_gain(self, lna_state: int, if_gain_red: int, agc: bool) -> None: pass
    def set_lo(self, lo_hz: float) -> None: self.cfg.lo_hz = lo_hz


# --- SDRplay ---------------------------------------------------------------------------

class SdrplaySource(IqSource):
    """Streams from the first RSP (preferring an RSP1B) through the SDRplay API."""

    _api_open = False

    def __init__(self, cfg: SourceConfig) -> None:
        super().__init__(cfg)
        self._lib = None
        self._dev = S.DeviceT()
        self._params: C.POINTER(S.DeviceParamsT) | None = None
        self._cbs = None
        self.device_name = ""

    @classmethod
    def _open_api(cls) -> C.CDLL:
        lib = S.load()
        if not cls._api_open:
            S.check(lib.sdrplay_api_Open(), "Open (is the sdrplay service running?)")
            cls._api_open = True
        return lib

    @classmethod
    def list_devices(cls) -> list[str]:
        lib = cls._open_api()
        devs = (S.DeviceT * 8)()
        n = C.c_uint(0)
        lib.sdrplay_api_LockDeviceApi()
        try:
            S.check(lib.sdrplay_api_GetDevices(devs, C.byref(n), 8), "GetDevices")
        finally:
            lib.sdrplay_api_UnlockDeviceApi()
        return [f"{S.HW_NAMES.get(d.hwVer, f'RSP hw{d.hwVer}')} {d.SerNo.decode(errors='replace')}"
                for d in devs[: n.value]]

    def start(self) -> None:
        if self.running:
            return
        lib = self._lib = self._open_api()
        devs = (S.DeviceT * 8)()
        n = C.c_uint(0)
        lib.sdrplay_api_LockDeviceApi()
        try:
            S.check(lib.sdrplay_api_GetDevices(devs, C.byref(n), 8), "GetDevices")
            if n.value == 0:
                raise S.SdrplayError("No SDRplay device found (is it plugged in / in use by another app?)")
            pick = next((d for d in devs[: n.value] if d.hwVer == 6), devs[0])
            C.memmove(C.byref(self._dev), C.byref(pick), C.sizeof(S.DeviceT))
            S.check(lib.sdrplay_api_SelectDevice(C.byref(self._dev)), "SelectDevice")
        finally:
            lib.sdrplay_api_UnlockDeviceApi()
        self.device_name = f"{S.HW_NAMES.get(self._dev.hwVer, 'RSP')} {self._dev.SerNo.decode(errors='replace')}"

        params = C.POINTER(S.DeviceParamsT)()
        S.check(lib.sdrplay_api_GetDeviceParams(self._dev.dev, C.byref(params)), "GetDeviceParams")
        self._params = params
        dp = params.contents.devParams.contents
        ch = params.contents.rxChannelA.contents
        c = self.cfg
        dp.fsFreq.fsHz = c.fs_hz
        dp.ppm = c.ppm
        ch.tunerParams.bwType = c.bw_khz
        ch.tunerParams.ifType = S.IF_ZERO
        ch.tunerParams.rfFreq.rfHz = c.lo_hz
        ch.tunerParams.gain.gRdB = c.if_gain_red
        ch.tunerParams.gain.LNAstate = c.lna_state
        ch.ctrlParams.decimation.enable = 1 if c.decimation > 1 else 0
        ch.ctrlParams.decimation.decimationFactor = c.decimation
        ch.ctrlParams.decimation.wideBandSignal = 0
        ch.ctrlParams.agc.enable = S.AGC_50HZ if c.agc else S.AGC_DISABLE
        ch.ctrlParams.agc.setPoint_dBfs = -30
        ch.ctrlParams.dcOffset.DCenable = 1
        ch.ctrlParams.dcOffset.IQenable = 1

        scale = np.float32(1 / 32768)

        def on_stream(xi, xq, _params, num, _reset, _ctx):
            if num:
                i = np.ctypeslib.as_array(xi, (num,)).astype(np.float32)
                q = np.ctypeslib.as_array(xq, (num,)).astype(np.float32)
                self.ring.write((i + 1j * q).astype(np.complex64) * scale)

        def on_event(event, tuner, _params, _ctx):
            if event == S.EVENT_POWER_OVERLOAD:
                ov = C.cast(_params, C.POINTER(C.c_int)).contents.value if _params else 0
                self.overload = ov == 0  # 0 = detected, 1 = corrected
                lib.sdrplay_api_Update(self._dev.dev, tuner, S.UPDATE_CTRL_OVERLOAD_ACK, 0)
            elif event == S.EVENT_DEVICE_REMOVED:
                self.error = "SDR removed"
                self.running = False

        self._cbs = S.CallbackFnsT(S.StreamCallback(on_stream), S.StreamCallback(lambda *a: None),
                                   S.EventCallback(on_event))
        err = lib.sdrplay_api_Init(self._dev.dev, C.byref(self._cbs), None)
        if err != 0:
            lib.sdrplay_api_ReleaseDevice(C.byref(self._dev))
            S.check(err, "Init")
        self.running = True
        self.error = ""

    def stop(self) -> None:
        if not self.running or self._lib is None:
            return
        self.running = False
        self._lib.sdrplay_api_Uninit(self._dev.dev)
        self._lib.sdrplay_api_ReleaseDevice(C.byref(self._dev))
        self._params = None

    def _update(self, reason: int) -> None:
        if self.running and self._lib is not None:
            S.check(self._lib.sdrplay_api_Update(self._dev.dev, S.TUNER_A, reason, 0), "Update")

    def set_gain(self, lna_state: int, if_gain_red: int, agc: bool) -> None:
        self.cfg.lna_state, self.cfg.if_gain_red, self.cfg.agc = lna_state, if_gain_red, agc
        if self.running and self._params:
            ch = self._params.contents.rxChannelA.contents
            ch.tunerParams.gain.LNAstate = lna_state
            ch.tunerParams.gain.gRdB = if_gain_red
            ch.ctrlParams.agc.enable = S.AGC_50HZ if agc else S.AGC_DISABLE
            self._update(S.UPDATE_TUNER_GR | S.UPDATE_CTRL_AGC)

    def set_lo(self, lo_hz: float) -> None:
        self.cfg.lo_hz = lo_hz
        if self.running and self._params:
            self._params.contents.rxChannelA.contents.tunerParams.rfFreq.rfHz = lo_hz
            self._update(S.UPDATE_TUNER_FRF)


# --- simulator ---------------------------------------------------------------------------

@dataclass
class SimStation:
    rf_hz: float
    kind: str          # 'cw' | 'ssb' | 'ft8' | 'carrier'
    level_db: float    # relative to full scale
    wpm: int = 22


class SimSource(IqSource):
    """Synthesises an IF spectrum from stations at fixed RF frequencies.

    `rf_to_bb` maps an RF frequency to a baseband offset using the same IF mapping as
    the display, so tuning the (real or simulated) K3 moves the stations correctly.
    """

    name = "Simulator"
    device_name = "Simulated IF"

    def __init__(self, cfg: SourceConfig, rf_to_bb: Callable[[float], float | None]) -> None:
        super().__init__(cfg)
        self.rf_to_bb = rf_to_bb
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        rng = np.random.default_rng(7)
        st: list[SimStation] = []
        for band_lo in (1_800_000, 3_500_000, 7_000_000, 10_100_000, 14_000_000, 18_068_000,
                        21_000_000, 24_890_000, 28_000_000, 50_000_000):
            for _ in range(10):  # CW end
                st.append(SimStation(band_lo + rng.uniform(5_000, 70_000), "cw",
                                     rng.uniform(-95, -55), int(rng.integers(16, 32))))
            st.append(SimStation(band_lo + 74_000 if band_lo != 50_000_000 else 50_313_000, "ft8", -80))
            for _ in range(8):   # phone
                st.append(SimStation(band_lo + rng.uniform(120_000, 290_000), "ssb", rng.uniform(-90, -50)))
        st.append(SimStation(14_100_000, "carrier", -70))  # beacon-ish
        self.stations = st
        self._rng = rng

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self.running = True
        self._thread = threading.Thread(target=self._run, name="sim-iq", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.running = False
        if self._thread:
            self._thread.join(timeout=1)

    def _run(self) -> None:
        fs = self.rate
        block = 10_000
        dt = block / fs
        t0 = 0.0
        rng = self._rng
        nxt = time.monotonic()
        while not self._stop.is_set():
            n = np.arange(block) / fs + t0
            x = (rng.standard_normal(block) + 1j * rng.standard_normal(block)).astype(np.complex64)
            x *= np.float32(10 ** (-108 / 20) * np.sqrt(fs / 2))  # noise floor ~-108 dBFS/Hz-ish
            for s in self.stations:
                bb = self.rf_to_bb(s.rf_hz)
                if bb is None or abs(bb) > fs * 0.48:
                    continue
                amp = 10 ** (s.level_db / 20)
                if s.kind == "cw":
                    # crude keying: on/off pattern from the station's speed
                    dot = 1.2 / s.wpm
                    key = ((n // dot).astype(np.int64) * 2654435761 % 7 > 2).astype(np.float32)
                    x += (amp * key * np.exp(2j * np.pi * bb * n)).astype(np.complex64)
                elif s.kind == "carrier":
                    x += (amp * np.exp(2j * np.pi * bb * n)).astype(np.complex64)
                elif s.kind == "ft8":
                    for k in range(6):
                        f = bb + 300 + k * 410
                        x += (amp * np.exp(2j * np.pi * (f + 6.25 * ((n * 6.25).astype(int) % 8)) * n)
                              ).astype(np.complex64)
                else:  # ssb: band-limited noise, 300-2700 Hz above the carrier
                    nb = rng.standard_normal(block) + 1j * rng.standard_normal(block)
                    spec = np.fft.fft(nb)
                    f = np.fft.fftfreq(block, 1 / fs)
                    spec[(f < 300) | (f > 2700)] = 0
                    syl = 0.5 + 0.5 * np.sin(2 * np.pi * 3.1 * n + s.rf_hz) ** 2
                    voice = np.fft.ifft(spec) * syl
                    x += (amp * 3 * voice * np.exp(2j * np.pi * bb * n)).astype(np.complex64)
            self.ring.write(x)
            t0 += dt
            nxt += dt
            delay = nxt - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            else:
                nxt = time.monotonic()
