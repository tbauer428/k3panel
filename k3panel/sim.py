"""A small simulated K3 for developing and testing without the radio.

It is deliberately approximate: it answers the commands the panel uses,
responds to the common switch-emulation (SWT/SWH) codes, and fakes meters.
"""
from __future__ import annotations

import random
from typing import Any

from .protocol import freq_cells

BAND_DEFAULTS = {0: 1_840_000, 1: 3_573_000, 2: 5_357_000, 3: 7_074_000, 4: 10_136_000,
                 5: 14_074_000, 6: 18_100_000, 7: 21_074_000, 8: 24_915_000,
                 9: 28_074_000, 10: 50_313_000}
BAND_EDGES = [(0, 1_800_000, 2_000_000), (1, 3_500_000, 4_000_000), (2, 5_330_000, 5_410_000),
              (3, 7_000_000, 7_300_000), (4, 10_100_000, 10_150_000), (5, 14_000_000, 14_350_000),
              (6, 18_068_000, 18_168_000), (7, 21_000_000, 21_450_000), (8, 24_890_000, 24_990_000),
              (9, 28_000_000, 29_700_000), (10, 50_000_000, 54_000_000)]
MODE_CYCLE = [1, 2, 3, 6, 5, 4]  # LSB USB CW DATA AM FM
MENU = [(0, "ALARM", "OFF"), (1, "IAMBIC", "B"), (3, "LCD BRT", "6"), (8, "RX EQ", "____ ____"),
        (14, "AFV TIM", "1"), (45, "AUTOINF", "NOR"), (57, "RS232", "38400"), (72, "TECH MD", "OFF")]

# simple numeric parameters: name -> (digits, lo, hi)
NUMERIC = {"AG": (3, 0, 255), "RG": (3, 0, 250), "SQ": (3, 0, 29), "MG": (3, 0, 60),
           "PC": (3, 0, 110), "KS": (3, 8, 50), "CP": (3, 0, 40), "ML": (3, 0, 60),
           "GT": (3, 2, 4), "PA": (1, 0, 1), "RA": (2, 0, 1), "AN": (1, 1, 2), "XF": (1, 1, 5),
           "DT": (1, 0, 3), "TM": (1, 0, 1), "AI": (1, 0, 3), "K3": (1, 0, 1)}
FLAGS = {"NB", "AR", "LK", "RT", "XT", "VX", "LN", "SB", "AP"}
SUBABLE = {"AG", "RG", "MD", "BW", "NB", "PA", "RA", "LK", "SQ", "XF", "BN"}


def band_of(hz: int) -> int | None:
    for b, lo, hi in BAND_EDGES:
        if lo <= hz <= hi:
            return b
    return None


class SimK3:
    def __init__(self) -> None:
        self.p: dict[str, Any] = {
            "FA": 14_074_000, "FB": 14_076_000, "MD": 2, "MD$": 2, "BN": 5, "BN$": 5,
            "BW": 280, "BW$": 280, "IS": 1500, "AG": 120, "AG$": 100, "RG": 250, "RG$": 250,
            "SQ": 0, "SQ$": 0, "MG": 20, "PC": 50, "KS": 22, "CP": 5, "ML": 10, "GT": 4,
            "PA": 0, "PA$": 0, "RA": 0, "RA$": 0, "AN": 1, "XF": 1, "XF$": 1, "DT": 0, "TM": 0,
            "AI": 0, "K3": 0, "NB": 0, "NB$": 0, "AR": 0, "LK": 0, "LK$": 0, "RT": 0, "XT": 0,
            "VX": 0, "LN": 0, "SB": 0, "AP": 0,
        }
        self.ro = 0
        self.split = False
        self.tx = False
        self.tune = False
        self.tx_test = False
        self.fine = False
        self.nr = self.notch = self.cwt = self.atu = False
        self.menu_idx: int | None = None
        self.s_level = 6.0
        self.nl = (11, 0)

    # -- helpers -----------------------------------------------------------
    def _set_fa(self, hz: int) -> None:
        hz = max(500_000, min(hz, 54_000_000))
        if not self.fine:
            hz -= hz % 10
        self.p["FA"] = hz
        if (b := band_of(hz)) is not None:
            self.p["BN"] = b
        if not self.split and self.p["LN"]:
            self.p["FB"] = hz

    def _change_band(self, delta: int) -> None:
        b = (self.p["BN"] + delta) % 11
        self.p["BN"] = b
        self.p["FA"] = BAND_DEFAULTS[b]
        self.p["FB"] = BAND_DEFAULTS[b] + 2000
        self.p["MD"] = 1 if b < 4 else 2
        if b == 4:
            self.p["MD"] = 3

    def _ds(self) -> str:
        if self.menu_idx is not None:
            text = MENU[self.menu_idx][2][:8].rjust(8)
            cells = [(c if c != " " else "@", False) for c in text]
        else:
            cells = [(c if c != " " else "@", dp) for c, dp in freq_cells(self.p["FA"], self.fine)]
        s = "".join(chr(ord(c) | (0x80 if dp else 0)) for c, dp in cells)
        a = 0x80 | (0x40 * bool(self.p["NB"])) | (0x20 * (self.p["AN"] == 2)) \
            | (0x10 * bool(self.p["PA"])) | (0x08 * bool(self.p["RA"])) \
            | (0x02 * bool(self.p["RT"])) | (0x01 * bool(self.p["XT"]))
        f = 0x80 | (0x40 * bool(self.p["SB"])) | (0x20 * bool(self.p["AR"])) \
            | (0x10 * self.atu) | (0x08 * self.cwt) | (0x04 * self.nr) | (0x02 * self.notch)
        return "DS" + s + chr(a) + chr(f)

    def _db(self) -> str:
        if self.menu_idx is not None:
            return "DB" + MENU[self.menu_idx][1]
        hz = self.p["FB"]
        mhz, rem = divmod(hz, 1_000_000)
        return f"DB{mhz}.{rem // 1000:03d}.{(rem % 1000) // 10:02d}"

    def _ic(self) -> str:
        a = 0x80 | (0x20 * self.tx_test)
        b = 0x80 | (0x40 * bool(self.p["LN"])) | (0x01 * bool(self.p["SB"]))
        c = 0x80
        d = 0x80 | (0x40 * bool(self.p["VX"]))
        e = 0x80 | 0x40
        return "IC" + "".join(map(chr, (a, b, c, d, e)))

    def _if(self) -> str:
        sign = "+" if self.ro >= 0 else "-"
        return (f"IF{self.p['FA']:011d}     {sign}{abs(self.ro):04d}{self.p['RT']}{self.p['XT']} 00"
                f"{int(self.tx)}{self.p['MD']}00{int(self.split)}0{self.p['DT']}1 ")

    def _meter(self) -> tuple[int, bool]:
        if self.tx:
            pwr = min(12, round(self.p["PC"] / 100 * 10)) if self.p["TM"] == 0 else random.randint(2, 5)
            return pwr, True
        self.s_level += random.uniform(-1.2, 1.2) + (7 - self.s_level) * 0.1
        self.s_level = max(0.0, min(21.0, self.s_level))
        return round(self.s_level), False

    def _switch(self, hold: bool, code: int) -> None:
        p = self.p
        if not hold:
            match code:
                case 9: self._change_band(-1)
                case 10: self._change_band(+1)
                case 17 | 18:
                    i = MODE_CYCLE.index(p["MD"]) if p["MD"] in MODE_CYCLE else 0
                    p["MD"] = MODE_CYCLE[(i + (1 if code == 18 else -1)) % len(MODE_CYCLE)]
                case 14: self.menu_idx = None if self.menu_idx is not None else 0
                case 16: self.tx = not self.tx
                case 11: p["FA"], p["FB"] = p["FB"], p["FA"]
                case 13: p["FB"] = p["FA"]
                case 24: p["PA"] ^= 1
                case 27: p["GT"] = 2 if p["GT"] == 4 else 4
                case 33: p["NB"] ^= 1
                case 34: self.nr = not self.nr
                case 32: self.notch = not self.notch
                case 40: self.cwt = not self.cwt
                case 45: p["RT"] ^= 1
                case 47: p["XT"] ^= 1
                case 53: self.ro = 0
                case 49: self.fine = not self.fine
                case 48: p["SB"] ^= 1
                case 26: p["AN"] = 2 if p["AN"] == 1 else 1
                case 25: p["AR"] ^= 1
                case 19: self.atu = True
        else:
            match code:
                case 24: p["RA"] ^= 1
                case 13: self.split = not self.split
                case 16: self.tx = self.tune = not self.tx
                case 18: self.tx_test = not self.tx_test
                case 50: p["LK"] ^= 1
                case 9: p["VX"] ^= 1
                case 19: self.atu = not self.atu

    # -- main entry --------------------------------------------------------
    def handle(self, raw: str) -> list[str]:
        """Process one command (without ';'); return response messages (without ';')."""
        cmd = raw.upper() if not raw[:2].upper() in ("KY", "DB") else raw[:2].upper() + raw[2:]
        p = self.p
        if not cmd:
            return []
        head, rest = cmd[:2], cmd[2:]
        sub = head in SUBABLE and rest.startswith("$")
        key = head + ("$" if sub else "")
        if sub:
            rest = rest[1:]

        if head in ("FA", "FB"):
            if rest:
                if head == "FA":
                    self._set_fa(int(rest))
                else:
                    p["FB"] = int(rest)
                return []
            return [f"{head}{p[head]:011d}"]
        if head == "MD":
            if rest:
                p[key] = int(rest)
                return []
            return [f"{key}{p[key]}"]
        if head in ("BW", "FW"):
            k = "BW" + ("$" if sub else "")
            if rest:
                p[k] = max(5, min(int(rest[:4]), 400))
                return []
            return [f"{head}{'$' if sub else ''}{p[k]:04d}"]
        if head == "IS":
            if rest:
                v = int(rest.strip())
                p["IS"] = 1500 if v == 9999 else max(300, min(v, 2700))
                return []
            return [f"IS {p['IS']:04d}"]
        if head in NUMERIC:
            w, lo, hi = NUMERIC[head]
            if rest:
                p[key] = max(lo, min(int(rest[:w]), hi))
                return []
            return [f"{key}{p[key]:0{w}d}"]
        if head in FLAGS:
            if rest:
                p[key] = int(rest[0] == "1")
                return []
            return [f"{key}{p[key]}"]
        if head == "BN":
            if rest:
                self._change_band(int(rest) - p["BN"])
                return []
            return [f"{key}{p['BN']:02d}"]
        if head == "SM":
            if rest.startswith("H"):
                return [f"SMH{round(self.s_level * 6.5):03d}"]
            lvl, _ = self._meter()
            return [f"SM{'$' if sub else ''}{0 if self.tx else lvl:04d}"]
        if head == "BG":
            lvl, tx = self._meter()
            return [f"BG{lvl:02d}{'T' if tx else 'R'}"]
        if head == "RO":
            if rest:
                self.ro = int(rest.replace(" ", "+"))
                return []
            return [f"RO{self.ro:+05d}"]
        if head in ("RU", "RD"):
            self.ro = max(-9999, min(9999, self.ro + (10 if head == "RU" else -10)))
            return []
        if head == "RC":
            self.ro = 0
            return []
        if head in ("UP", "DN"):
            step = {"0": 1, "1": 10, "2": 20, "3": 50, "4": 1000, "5": 2000, "6": 3000,
                    "7": 5000, "8": 100, "9": 200}.get(rest[-1:] or "1", 10)
            sign = 1 if head == "UP" else -1
            if self.menu_idx is not None and not rest.startswith("B"):
                return []  # parameter change: not simulated
            if rest.startswith("B"):
                if self.menu_idx is not None:
                    self.menu_idx = (self.menu_idx + sign) % len(MENU)
                else:
                    p["FB"] += sign * step
            else:
                self._set_fa(p["FA"] + sign * step)
            return []
        if head == "FT":
            if rest:
                self.split = rest == "1"
                return []
            return [f"FT{int(self.split)}"]
        if head == "FR":
            if rest:
                self.split = False
                return []
            return ["FR0"]
        if head == "TX":
            self.tx = True
            return []
        if head == "RX":
            self.tx = self.tune = False
            return []
        if head == "TQ":
            return [f"TQ{int(self.tx)}"]
        if head == "SW":
            if rest[:1] in ("T", "H"):
                self._switch(rest[0] == "H", int(rest[1:]))
                return []
            return ["SW013" if self.tx else "SW010"]
        if head == "MN":
            if rest:
                n = int(rest)
                ids = [m[0] for m in MENU]
                self.menu_idx = None if n == 255 else (ids.index(n) if n in ids else 0)
                return []
            return [f"MN{255 if self.menu_idx is None else MENU[self.menu_idx][0]:03d}"]
        if head == "NL":
            if rest:
                self.nl = (int(rest[:2]), int(rest[2:4]))
                return []
            return [f"NL{self.nl[0]:02d}{self.nl[1]:02d}"]
        simple = {
            "ID": "ID017", "OM": "OM APXSD-----", "RV": f"RV{rest[:1]}05.67" if rest else "?",
            "DS": self._ds(), "DB": self._db(), "IC": self._ic(), "IF": self._if(),
            "CW": "CW60", "FI": "FI5000", "SD": "SD0005",
        }
        if head in simple:
            return [simple[head]]
        if head in ("KY", "DB", "TT", "DE", "SP", "PS", "ES", "DV", "LN", "TE"):
            return []
        return ["?"]
