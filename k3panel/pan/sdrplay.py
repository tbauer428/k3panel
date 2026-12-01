"""Minimal ctypes binding to the SDRplay API v3 (sdrplay_api_*), enough to stream from an RSP.

Only the struct members we touch are declared; trailing members are omitted, which is
safe because the API owns these structs and we only access them through pointers.
Layouts are checked against the installed headers by tests/test_sdrplay_layout.py.
"""
from __future__ import annotations

import ctypes as C
import ctypes.util
import sys
from pathlib import Path

# --- structs (from sdrplay_api*.h, API 3.x) -------------------------------------


class FsFreqT(C.Structure):
    _fields_ = [("fsHz", C.c_double), ("syncUpdate", C.c_ubyte), ("reCal", C.c_ubyte)]


class SyncUpdateT(C.Structure):
    _fields_ = [("sampleNum", C.c_uint), ("period", C.c_uint)]


class ResetFlagsT(C.Structure):
    _fields_ = [("resetGainUpdate", C.c_ubyte), ("resetRfUpdate", C.c_ubyte),
                ("resetFsUpdate", C.c_ubyte)]


class DevParamsT(C.Structure):  # prefix only
    _fields_ = [("ppm", C.c_double), ("fsFreq", FsFreqT), ("syncUpdate", SyncUpdateT),
                ("resetFlags", ResetFlagsT), ("mode", C.c_int), ("samplesPerPkt", C.c_uint)]


class GainValuesT(C.Structure):
    _fields_ = [("curr", C.c_float), ("max", C.c_float), ("min", C.c_float)]


class GainT(C.Structure):
    _fields_ = [("gRdB", C.c_int), ("LNAstate", C.c_ubyte), ("syncUpdate", C.c_ubyte),
                ("minGr", C.c_int), ("gainVals", GainValuesT)]


class RfFreqT(C.Structure):
    _fields_ = [("rfHz", C.c_double), ("syncUpdate", C.c_ubyte)]


class DcOffsetTunerT(C.Structure):
    _fields_ = [("dcCal", C.c_ubyte), ("speedUp", C.c_ubyte), ("trackTime", C.c_int),
                ("refreshRateTime", C.c_int)]


class TunerParamsT(C.Structure):
    _fields_ = [("bwType", C.c_int), ("ifType", C.c_int), ("loMode", C.c_int), ("gain", GainT),
                ("rfFreq", RfFreqT), ("dcOffsetTuner", DcOffsetTunerT)]


class DcOffsetT(C.Structure):
    _fields_ = [("DCenable", C.c_ubyte), ("IQenable", C.c_ubyte)]


class DecimationT(C.Structure):
    _fields_ = [("enable", C.c_ubyte), ("decimationFactor", C.c_ubyte), ("wideBandSignal", C.c_ubyte)]


class AgcT(C.Structure):
    _fields_ = [("enable", C.c_int), ("setPoint_dBfs", C.c_int), ("attack_ms", C.c_ushort),
                ("decay_ms", C.c_ushort), ("decay_delay_ms", C.c_ushort),
                ("decay_threshold_dB", C.c_ushort), ("syncUpdate", C.c_int)]


class ControlParamsT(C.Structure):
    _fields_ = [("dcOffset", DcOffsetT), ("decimation", DecimationT), ("agc", AgcT),
                ("adsbMode", C.c_int)]


class RxChannelParamsT(C.Structure):  # prefix only
    _fields_ = [("tunerParams", TunerParamsT), ("ctrlParams", ControlParamsT)]


class DeviceParamsT(C.Structure):
    _fields_ = [("devParams", C.POINTER(DevParamsT)), ("rxChannelA", C.POINTER(RxChannelParamsT)),
                ("rxChannelB", C.POINTER(RxChannelParamsT))]


class DeviceT(C.Structure):
    _fields_ = [("SerNo", C.c_char * 64), ("hwVer", C.c_ubyte), ("tuner", C.c_int),
                ("rspDuoMode", C.c_int), ("valid", C.c_ubyte), ("rspDuoSampleFreq", C.c_double),
                ("dev", C.c_void_p)]


class StreamCbParamsT(C.Structure):
    _fields_ = [("firstSampleNum", C.c_uint), ("grChanged", C.c_int), ("rfChanged", C.c_int),
                ("fsChanged", C.c_int), ("numSamples", C.c_uint)]


StreamCallback = C.CFUNCTYPE(None, C.POINTER(C.c_short), C.POINTER(C.c_short),
                             C.POINTER(StreamCbParamsT), C.c_uint, C.c_uint, C.c_void_p)
EventCallback = C.CFUNCTYPE(None, C.c_int, C.c_int, C.c_void_p, C.c_void_p)


class CallbackFnsT(C.Structure):
    _fields_ = [("StreamACbFn", StreamCallback), ("StreamBCbFn", StreamCallback),
                ("EventCbFn", EventCallback)]


# --- constants ---------------------------------------------------------------------

HW_NAMES = {1: "RSP1", 255: "RSP1A", 2: "RSP2", 3: "RSPduo", 4: "RSPdx", 6: "RSP1B", 7: "RSPdx-R2"}
TUNER_A = 1
BW_0_200, BW_0_300, BW_0_600, BW_1_536 = 200, 300, 600, 1536
IF_ZERO = 0
AGC_DISABLE, AGC_50HZ = 0, 2
EVENT_GAIN_CHANGE, EVENT_POWER_OVERLOAD, EVENT_DEVICE_REMOVED = 0, 1, 2
UPDATE_DEV_PPM = 0x00000002
UPDATE_TUNER_GR = 0x00008000
UPDATE_TUNER_FRF = 0x00020000
UPDATE_CTRL_AGC = 0x01000000
UPDATE_CTRL_OVERLOAD_ACK = 0x04000000


class SdrplayError(RuntimeError):
    pass


def _lib_candidates() -> list[str]:
    names = []
    found = ctypes.util.find_library("sdrplay_api")
    if found:
        names.append(found)
    if sys.platform == "win32":
        names += [r"C:\Program Files\SDRplay\API\x64\sdrplay_api.dll", "sdrplay_api.dll"]
    elif sys.platform == "darwin":
        names += ["/usr/local/lib/libsdrplay_api.so.3", "/usr/local/lib/libsdrplay_api.dylib"]
    else:
        names += ["libsdrplay_api.so.3", "/usr/lib/libsdrplay_api.so", "/usr/local/lib/libsdrplay_api.so"]
    return names


_lib: C.CDLL | None = None


def load() -> C.CDLL:
    """Load the API library (raises SdrplayError if it isn't installed)."""
    global _lib
    if _lib is not None:
        return _lib
    errors = []
    for name in _lib_candidates():
        if "/" in name and not Path(name).exists():
            continue
        try:
            lib = C.CDLL(name)
            break
        except OSError as e:
            errors.append(str(e))
    else:
        raise SdrplayError("SDRplay API library not found. Install the SDRplay API 3.x "
                           "(and make sure its service is running).")
    lib.sdrplay_api_GetErrorString.restype = C.c_char_p
    lib.sdrplay_api_GetErrorString.argtypes = [C.c_int]
    lib.sdrplay_api_ApiVersion.argtypes = [C.POINTER(C.c_float)]
    lib.sdrplay_api_GetDevices.argtypes = [C.POINTER(DeviceT), C.POINTER(C.c_uint), C.c_uint]
    lib.sdrplay_api_SelectDevice.argtypes = [C.POINTER(DeviceT)]
    lib.sdrplay_api_ReleaseDevice.argtypes = [C.POINTER(DeviceT)]
    lib.sdrplay_api_GetDeviceParams.argtypes = [C.c_void_p, C.POINTER(C.POINTER(DeviceParamsT))]
    lib.sdrplay_api_Init.argtypes = [C.c_void_p, C.POINTER(CallbackFnsT), C.c_void_p]
    lib.sdrplay_api_Uninit.argtypes = [C.c_void_p]
    lib.sdrplay_api_Update.argtypes = [C.c_void_p, C.c_int, C.c_uint, C.c_uint]
    _lib = lib
    return lib


def check(err: int, what: str) -> None:
    if err != 0:
        msg = load().sdrplay_api_GetErrorString(err)
        raise SdrplayError(f"{what}: {msg.decode() if msg else err}")


def api_version() -> float:
    v = C.c_float()
    check(load().sdrplay_api_ApiVersion(C.byref(v)), "ApiVersion")
    return round(v.value, 2)
