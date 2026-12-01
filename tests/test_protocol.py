import unittest

from k3panel import protocol as P
from k3panel.sim import SimK3


class FramerTest(unittest.TestCase):
    def test_split_across_chunks(self):
        f = P.Framer()
        self.assertEqual(f.feed(b"FA000143"), [])
        self.assertEqual(f.feed(b"26010;MD2;BG0"), ["FA00014326010", "MD2"])
        self.assertEqual(f.feed(b"4R;"), ["BG04R"])

    def test_high_bit_bytes_survive(self):
        f = P.Framer()
        (msg,) = f.feed(b"DS14\xb326\xb01@\x80\x80;")
        self.assertEqual(msg[4], "\xb3")


class ParseTest(unittest.TestCase):
    # Responses captured from a real K3 (MCU 05.67).
    def test_real_responses(self):
        self.assertEqual(P.parse("FA00014326010"), {"vfo_a": 14_326_010})
        self.assertEqual(P.parse("MD$3"), {"mode_b": 3})
        self.assertEqual(P.parse("BW0280"), {"bw": 2800})
        self.assertEqual(P.parse("BW$0025"), {"bw_b": 250})
        self.assertEqual(P.parse("IS 1500"), {"shift": 1500})
        self.assertEqual(P.parse("GT004"), {"agc": 4})
        self.assertEqual(P.parse("NL1100"), {"nb_dsp": 11, "nb_if": 0})
        self.assertEqual(P.parse("BG04R"), {"bar": 4, "bar_tx": False})
        self.assertEqual(P.parse("SMH000"), {"smeter_hr": 0})
        self.assertEqual(P.parse("SM$0000"), {"smeter_b": 0})
        self.assertEqual(P.parse("RO+0000"), {"rit_offset": 0})
        self.assertEqual(P.parse("RO-0120"), {"rit_offset": -120})
        self.assertEqual(P.parse("FI6500"), {"if_center": 8_216_500})
        self.assertEqual(P.parse("CW55"), {"pitch": 550})
        self.assertEqual(P.parse("RVM05.67"), {"rev_M": "05.67"})
        self.assertEqual(P.parse("OM APX---------")["options"], frozenset("APX"))
        self.assertAlmostEqual(P.parse("SW013")["swr"], 1.3)

    def test_if(self):
        u = P.parse("IF00014326010     +000000 0002000001 ")
        self.assertEqual(u["vfo_a"], 14_326_010)
        self.assertEqual(u["mode"], 2)
        self.assertFalse(u["tx"] or u["rit"] or u["xit"] or u["split"])
        self.assertEqual(u["rit_offset"], 0)

    def test_ds(self):
        u = P.parse("DS14\xb326\xb01@\x80\x80")
        text = "".join(("." if dp else "") + c for c, dp in u["ds"])
        self.assertEqual(text, "14.326.01 ")
        self.assertTrue(P.cells_look_like_freq(u["ds"]))
        self.assertFalse(any(u["ds_icons"].values()))

    def test_ds_menu_not_freq(self):
        u = P.parse("DS@@@@@@ON\x80\x80")
        self.assertFalse(P.cells_look_like_freq(u["ds"]))

    def test_ic(self):
        ic = P.parse("IC\x82\x88\x80\xb0\x80")["ic"]
        self.assertTrue(ic["mem_band_sel"])
        self.assertTrue(ic["sub_ant_main"])
        self.assertTrue(ic["essb"])
        self.assertFalse(ic["sub_on"])

    def test_bad_input_is_ignored(self):
        self.assertEqual(P.parse("?"), {})
        self.assertEqual(P.parse("FAxyz"), {})
        self.assertEqual(P.parse("ZZ123"), {})
        self.assertEqual(P.parse(""), {})

    def test_freq_cells_roundtrip(self):
        cells = P.freq_cells(14_326_010)
        self.assertEqual(cells, P.parse("DS14\xb326\xb01@\x80\x80")["ds"])
        self.assertEqual("".join(c for c, _ in P.freq_cells(7_040_000)), " 704000 ")
        self.assertTrue(P.cells_look_like_freq(P.freq_cells(144_200_000)))

    def test_fmt_set(self):
        self.assertEqual(P.fmt_set("vfo_a", 14_074_000), "FA00014074000;")
        self.assertEqual(P.fmt_set("bw", 2800), "BW0280;")
        self.assertEqual(P.fmt_set("shift", 1500), "IS 1500;")
        self.assertEqual(P.fmt_set("rit_offset", -50), "RO-0050;")
        self.assertEqual(P.fmt_set("rit_offset", 120), "RO+0120;")
        self.assertEqual(P.fmt_set("af_b", 7), "AG$007;")
        self.assertEqual(P.fmt_set("split", False), "FR0;")


class SimRoundTripTest(unittest.TestCase):
    """Every SET the panel can send is accepted by the sim and reads back through parse()."""

    def test_set_then_get(self):
        sim = SimK3()
        cases = {"vfo_a": 7_074_000, "vfo_b": 7_076_000, "mode": 3, "bw": 500, "shift": 1200,
                 "af": 80, "rf": 200, "power": 25, "mic": 30, "comp": 10, "keyer_wpm": 28,
                 "rit_offset": -150, "preamp": 1, "att": 1, "nb": True, "rit": True}
        get = {"vfo_a": "FA", "vfo_b": "FB", "mode": "MD", "bw": "BW", "shift": "IS", "af": "AG",
               "rf": "RG", "power": "PC", "mic": "MG", "comp": "CP", "keyer_wpm": "KS",
               "rit_offset": "RO", "preamp": "PA", "att": "RA", "nb": "NB", "rit": "RT"}
        for field, value in cases.items():
            self.assertEqual(sim.handle(P.fmt_set(field, value)[:-1]), [])
            (resp,) = sim.handle(get[field])
            self.assertEqual(P.parse(resp)[field], value, field)

    def test_sim_ds_parses(self):
        sim = SimK3()
        (resp,) = sim.handle("DS")
        u = P.parse(resp)
        self.assertTrue(P.cells_look_like_freq(u["ds"]))
        sim.handle("SWT14")  # MENU
        u = P.parse(sim.handle("DS")[0])
        self.assertFalse(P.cells_look_like_freq(u["ds"]))
        self.assertEqual(P.parse(sim.handle("MN")[0])["menu"], 0)


if __name__ == "__main__":
    unittest.main()
