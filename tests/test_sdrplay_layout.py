"""Check the ctypes struct layouts against the installed SDRplay headers (needs gcc + headers)."""
import ctypes as C
import os
import shutil
import subprocess
import tempfile
import unittest

from k3panel.pan import sdrplay as S

HEADER = "/usr/include/sdrplay_api.h"

# (C type, member path, ctypes struct, attribute path)
CHECKS = [
    ("sdrplay_api_DeviceT", "hwVer", S.DeviceT, "hwVer"),
    ("sdrplay_api_DeviceT", "tuner", S.DeviceT, "tuner"),
    ("sdrplay_api_DeviceT", "valid", S.DeviceT, "valid"),
    ("sdrplay_api_DeviceT", "rspDuoSampleFreq", S.DeviceT, "rspDuoSampleFreq"),
    ("sdrplay_api_DeviceT", "dev", S.DeviceT, "dev"),
    ("sdrplay_api_DevParamsT", "ppm", S.DevParamsT, "ppm"),
    ("sdrplay_api_DevParamsT", "fsFreq", S.DevParamsT, "fsFreq"),
    ("sdrplay_api_DevParamsT", "mode", S.DevParamsT, "mode"),
    ("sdrplay_api_DevParamsT", "samplesPerPkt", S.DevParamsT, "samplesPerPkt"),
    ("sdrplay_api_RxChannelParamsT", "tunerParams", S.RxChannelParamsT, "tunerParams"),
    ("sdrplay_api_RxChannelParamsT", "ctrlParams", S.RxChannelParamsT, "ctrlParams"),
    ("sdrplay_api_TunerParamsT", "gain", S.TunerParamsT, "gain"),
    ("sdrplay_api_TunerParamsT", "rfFreq", S.TunerParamsT, "rfFreq"),
    ("sdrplay_api_TunerParamsT", "dcOffsetTuner", S.TunerParamsT, "dcOffsetTuner"),
    ("sdrplay_api_GainT", "LNAstate", S.GainT, "LNAstate"),
    ("sdrplay_api_GainT", "minGr", S.GainT, "minGr"),
    ("sdrplay_api_ControlParamsT", "decimation", S.ControlParamsT, "decimation"),
    ("sdrplay_api_ControlParamsT", "agc", S.ControlParamsT, "agc"),
    ("sdrplay_api_ControlParamsT", "adsbMode", S.ControlParamsT, "adsbMode"),
    ("sdrplay_api_AgcT", "syncUpdate", S.AgcT, "syncUpdate"),
    ("sdrplay_api_StreamCbParamsT", "numSamples", S.StreamCbParamsT, "numSamples"),
]
SIZES = [("sdrplay_api_DeviceT", S.DeviceT), ("sdrplay_api_TunerParamsT", S.TunerParamsT),
         ("sdrplay_api_ControlParamsT", S.ControlParamsT), ("sdrplay_api_DeviceParamsT", S.DeviceParamsT),
         ("sdrplay_api_CallbackFnsT", S.CallbackFnsT), ("sdrplay_api_StreamCbParamsT", S.StreamCbParamsT)]


@unittest.skipUnless(shutil.which("gcc") and os.path.exists(HEADER), "needs gcc and SDRplay headers")
class LayoutTest(unittest.TestCase):
    def test_offsets_and_sizes_match_headers(self):
        lines = ['#include <stdio.h>', '#include <stddef.h>', '#include <sdrplay_api.h>', 'int main(void){']
        for ctype, member, _, _ in CHECKS:
            lines.append(f'printf("%zu\\n", offsetof({ctype}, {member}));')
        for ctype, _ in SIZES:
            lines.append(f'printf("%zu\\n", sizeof({ctype}));')
        lines.append("return 0;}")
        with tempfile.TemporaryDirectory() as d:
            src, exe = os.path.join(d, "l.c"), os.path.join(d, "l")
            with open(src, "w") as f:
                f.write("\n".join(lines))
            subprocess.run(["gcc", "-o", exe, src], check=True)
            out = [int(x) for x in subprocess.run([exe], capture_output=True, text=True).stdout.split()]
        for (ctype, member, struct, attr), want in zip(CHECKS, out):
            self.assertEqual(getattr(struct, attr).offset, want, f"{ctype}.{member}")
        for (ctype, struct), want in zip(SIZES, out[len(CHECKS):]):
            if struct in (S.DeviceT, S.TunerParamsT, S.ControlParamsT, S.DeviceParamsT,
                          S.CallbackFnsT, S.StreamCbParamsT):
                self.assertEqual(C.sizeof(struct), want, ctype)


if __name__ == "__main__":
    unittest.main()
