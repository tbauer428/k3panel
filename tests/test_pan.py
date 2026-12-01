import time
import unittest

import numpy as np

from k3panel.pan.dsp import (IfMapping, bin_to_columns, fft_size_for, passband_offset,
                             power_spectrum_db)
from k3panel.pan.sources import IqRing, SimSource, SourceConfig


class MappingTest(unittest.TestCase):
    def test_inverted_roundtrip_and_direction(self):
        state = {"vfo_a": 14_074_000, "mode": 2, "shift": 1500, "if_center": 8_216_500, "band": 5}
        m = IfMapping.from_state(state, lo_hz=8_065_000)
        self.assertTrue(m.inverted)
        self.assertAlmostEqual(m.bb_to_rf(m.rf_to_bb(14_080_000.0)), 14_080_000.0)
        # higher RF -> lower IF when inverted
        self.assertLess(m.rf_to_bb(14_080_000.0), m.rf_to_bb(14_070_000.0))
        # passband centre lands on the IF centre
        self.assertAlmostEqual(m.rf_to_bb(14_075_500.0) + 8_065_000, 8_216_500)

    def test_six_metres_not_inverted(self):
        m = IfMapping.from_state({"vfo_a": 50_313_000, "band": 10}, lo_hz=8_065_000)
        self.assertFalse(m.inverted)
        self.assertGreater(m.rf_to_bb(50_320_000.0), m.rf_to_bb(50_310_000.0))

    def test_passband_offsets(self):
        self.assertEqual(passband_offset({"mode": 1, "shift": 1500}), -1500)
        self.assertEqual(passband_offset({"mode": 3, "shift": 600, "pitch": 600}), 0)
        self.assertEqual(passband_offset({"mode": 5}), 0)


class SpectrumTest(unittest.TestCase):
    def test_tone_lands_in_right_column(self):
        rate = 1_000_000.0
        state = {"vfo_a": 7_074_000, "mode": 2, "shift": 1500, "if_center": 8_215_000, "band": 3}
        m = IfMapping.from_state(state, lo_hz=8_065_000)
        tone_rf = 7_060_000.0
        bb = m.rf_to_bb(tone_rf)
        n = fft_size_for(rate, 50_000, 500)
        t = np.arange(n) / rate
        iq = (0.1 * np.exp(2j * np.pi * bb * t)).astype(np.complex64)
        p = power_spectrum_db(iq)
        centre = m.bb_to_rf(0) * 0 + 7_074_000
        cols = bin_to_columns(p, rate, m, centre - 25_000, centre + 25_000, 500)
        peak_col = int(np.nanargmax(cols))
        peak_rf = centre - 25_000 + (peak_col + 0.5) * 100
        self.assertLess(abs(peak_rf - tone_rf), 150)
        self.assertGreater(np.nanmax(cols), -25)

    def test_out_of_coverage_is_nan(self):
        m = IfMapping(lo_hz=8_065_000, if_center=8_215_000, rf_center=14_000_000, inverted=True)
        p = np.zeros(4096, np.float32)
        cols = bin_to_columns(p, 1_000_000, m, 13_000_000, 15_000_000, 100)
        self.assertTrue(np.isnan(cols[0]) and np.isnan(cols[-1]))
        self.assertFalse(np.isnan(cols[50]))


class RingTest(unittest.TestCase):
    def test_wraparound(self):
        r = IqRing(10)
        r.write(np.arange(7).astype(np.complex64))
        r.write(np.arange(7, 13).astype(np.complex64))
        np.testing.assert_array_equal(r.latest(5).real, [8, 9, 10, 11, 12])
        self.assertIsNone(IqRing(10).latest(3))


class SimSourceTest(unittest.TestCase):
    def test_produces_samples_in_real_time(self):
        src = SimSource(SourceConfig(), rf_to_bb=lambda rf: None)
        src.start()
        time.sleep(0.25)
        src.stop()
        self.assertGreater(src.ring.total, 100_000)


if __name__ == "__main__":
    unittest.main()
