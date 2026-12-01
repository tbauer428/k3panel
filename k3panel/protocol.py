"""Elecraft K3 CAT protocol: message framing and response parsing.

Reference: Elecraft "K3S/K3/KX3/KX2 Programmer's Reference", rev. G5.
This module is pure Python (no Qt) so it can be unit-tested and reused.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

MODES = {1: "LSB", 2: "USB", 3: "CW", 4: "FM", 5: "AM", 6: "DATA", 7: "CW-R", 9: "DATA-R"}
DATA_SUBMODES = {0: "DATA A", 1: "AFSK A", 2: "FSK D", 3: "PSK D"}
BANDS = {0: "160m", 1: "80m", 2: "60m", 3: "40m", 4: "30m", 5: "20m",
         6: "17m", 7: "15m", 8: "12m", 9: "10m", 10: "6m"}
BANDS.update({16 + i: f"XV{i + 1}" for i in range(9)})

# Option module letters in the OM response, by position (K3/K3S).
OPTION_LETTERS = "APXSDFfLVR"
OPTION_NAMES = {
    "A": "ATU (KAT3)", "P": "100 W PA (KPA3)", "X": "XVTR / RX I/O (KXV3)",
    "S": "Sub receiver (KRX3)", "D": "DVR (KDVR3)", "F": "Band-pass filters, main",
    "f": "Band-pass filters, sub", "L": "Preamp 2 on this band", "V": "KSYN3A synth",
    "R": "K3S RF board",
}

# Commands that accept a '$' suffix to target VFO B / the sub receiver.
SUB_CMDS = frozenset("AG BN BW FW LK MD NB NL PA RA RG SM SQ XF".split())


class Framer:
    """Splits the K3's byte stream into ';'-terminated messages.

    Decodes as latin-1 so the high-bit bytes in DS/IC responses survive intact.
    (TB responses can embed ';' in decoded text; TB isn't used yet.)
    """

    MAX_PENDING = 512

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> list[str]:
        self._buf += data
        out: list[str] = []
        while (i := self._buf.find(b";")) >= 0:
            out.append(self._buf[:i].decode("latin-1"))
            del self._buf[: i + 1]
        if len(self._buf) > self.MAX_PENDING:  # line noise / wrong baud rate
            self._buf.clear()
        return out


@dataclass(frozen=True)
class Msg:
    cmd: str   # "FA", "MD", "SMH", ...
    sub: bool  # '$' variant (VFO B / sub RX)
    data: str


def split(raw: str) -> Msg:
    if raw.startswith("?"):
        return Msg("?", False, "")
    cmd, rest = raw[:2].upper(), raw[2:]
    if cmd == "SM" and rest.startswith("H"):
        cmd, rest = "SMH", rest[1:]
    sub = cmd in SUB_CMDS and rest.startswith("$")
    if sub:
        rest = rest[1:]
    return Msg(cmd, sub, rest)


# --- DS (VFO A text + icons) -------------------------------------------------

# Placeholder characters the K3 uses for glyphs its 7-segment VFO A can show
# (Programmer's Reference, Table 3). Mapped to tokens the renderer understands.
DS_CHAR_MAP = {
    "<": "L", ">": "-", "@": " ", "K": "H", "M": "n", "Q": "O", "V": "U", "W": "I",
    "X": "ĉ",  # c with bar
    "Z": "c", "[": "ř",  # r with bar
    "\\": "λ",
    # RX/TX EQ mini bar-graph levels 1..5 ('>' doubles as level 3 / dash)
    "_": "▁", "=": "▂", "]": "▄", "^": "█",
}

DS_ICON_BITS_A = {"nb": 0x40, "ant2": 0x20, "preamp": 0x10, "att": 0x08, "rit": 0x02, "xit": 0x01}
DS_ICON_BITS_F = {"sub": 0x40, "rx_ant": 0x20, "atu": 0x10, "cwt": 0x08, "nr": 0x04,
                  "notch": 0x02, "man_notch": 0x01}  # valid in K31 mode only

Cell = tuple[str, bool]  # (glyph, decimal point to the left)


def decode_ds(data: str) -> tuple[list[Cell], dict[str, bool]]:
    cells: list[Cell] = []
    for ch in data[:8]:
        o = ord(ch)
        c = chr(o & 0x7F)
        cells.append((DS_CHAR_MAP.get(c, c), bool(o & 0x80)))
    a = ord(data[8]) if len(data) > 8 else 0x80
    f = ord(data[9]) if len(data) > 9 else 0x80
    icons = {k: bool(a & b) for k, b in DS_ICON_BITS_A.items()}
    icons.update({k: bool(f & b) for k, b in DS_ICON_BITS_F.items()})
    return cells, icons


def freq_cells(hz: int, fine: bool = False) -> list[Cell]:
    """Render a frequency the way the K3 shows it on VFO A (e.g. '14.326.01 ')."""
    mhz, rem = divmod(max(hz, 0), 1_000_000)
    khz, hz_part = divmod(rem, 1000)
    tens, ones = divmod(hz_part, 10)
    if mhz >= 100:  # transverter bands: drop the 1 Hz digit
        s = f"{mhz:3d}{khz:03d}{tens:02d}"
        dps = {3, 6}
    else:
        s = f"{mhz:2d}{khz:03d}{tens:02d}" + (str(ones) if fine else " ")
        dps = {2, 5}
    return [(c, i in dps) for i, c in enumerate(s)]


def cells_look_like_freq(cells: list[Cell]) -> bool:
    """True if VFO A is showing a frequency (vs. a menu value, NB level, etc.)."""
    if len(cells) != 8:
        return False
    if not all(c.isdigit() or c == " " for c, _ in cells):
        return False
    return [i for i, (_, dp) in enumerate(cells) if dp] in ([2, 5], [3, 6])


# --- IC (icons / misc status) ------------------------------------------------

IC_BITS = {
    # byte a
    0: {"bset": 0x40, "tx_test": 0x20, "mw_power": 0x10, "msg_bank2": 0x08,
        "msg_playing": 0x04, "mem_band_sel": 0x02, "preset_ii": 0x01},
    # byte b (sub RX)
    1: {"linked": 0x40, "bands_independent": 0x20, "diversity": 0x10,
        "sub_ant_main": 0x08, "sub_aux_bnc": 0x04, "sub_nb": 0x02, "sub_on": 0x01},
    # byte c (CW/DATA)
    2: {"full_qsk": 0x40, "dual_pb": 0x20, "vox_cw": 0x10, "dual_tone_fsk": 0x08,
        "fsk_normal": 0x04, "sync_data": 0x02, "text_to_terminal": 0x01},
    # byte d (voice)
    3: {"vox_voice": 0x40, "essb": 0x20, "noise_gate": 0x10, "am_sync": 0x08,
        "pl_tone": 0x04, "rptr_plus": 0x02, "rptr_minus": 0x01},
    # byte e (misc)
    4: {"shift_10hz": 0x40, "am_sync_usb": 0x20, "main_squelched": 0x10,
        "sub_squelched": 0x08, "sub_nr": 0x04},
}


def decode_ic(data: str) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for idx, bits in IC_BITS.items():
        if idx < len(data):
            byte = ord(data[idx])
            out.update({k: bool(byte & b) for k, b in bits.items()})
    return out


# --- response parsers --------------------------------------------------------

def _p_if(d: str) -> dict[str, Any]:
    # IF[f]*****+yyyyrx*00tmvspbd1*
    out: dict[str, Any] = {
        "vfo_a": int(d[0:11]),
        "rit_offset": int(d[16:21]),
        "rit": d[21] == "1",
        "xit": d[22] == "1",
        "tx": d[26] == "1",
        "mode": int(d[27]),
        "scan": d[29] == "1",
        "split": d[30] == "1",
    }
    if len(d) > 32 and d[32].isdigit():
        out["data_mode"] = int(d[32])
    return out


def _p_ds(d: str) -> dict[str, Any]:
    cells, icons = decode_ds(d)
    return {"ds": cells, "ds_icons": icons}


def _p_om(d: str) -> dict[str, Any]:
    letters = d.strip()
    return {"options": frozenset(c for c in letters if c in OPTION_LETTERS)}


def _flag(name: str) -> Callable[[Msg], dict[str, Any]]:
    return lambda m: {name + ("_b" if m.sub else ""): m.data[:1] == "1"}


def _num(name: str, scale: float = 1, width: int | None = None) -> Callable[[Msg], dict[str, Any]]:
    def parse(m: Msg) -> dict[str, Any]:
        raw = m.data if width is None else m.data[:width]
        v = int(raw.strip())
        return {name + ("_b" if m.sub else ""): v * scale if scale != 1 else v}
    return parse


_PARSERS: dict[str, Callable[[Msg], dict[str, Any]]] = {
    "FA": _num("vfo_a"),
    "FB": _num("vfo_b"),
    "MD": _num("mode"),
    "BW": _num("bw", 10),
    "FW": _num("bw", 10, 4),  # K31 format
    "IS": _num("shift"),
    "AG": _num("af"),
    "RG": _num("rf"),
    "SQ": _num("squelch"),
    "MG": _num("mic"),
    "PC": _num("power", width=3),
    "KS": _num("keyer_wpm"),
    "CP": _num("comp"),
    "ML": _num("mon"),
    "GT": _num("agc", width=3),  # 2 = fast, 4 = slow
    "NB": _flag("nb"),
    "PA": _num("preamp"),
    "RA": _num("att"),
    "AN": _num("ant"),
    "AR": _flag("rx_ant"),
    "BN": _num("band"),
    "SM": _num("smeter"),
    "SMH": _num("smeter_hr"),
    "TQ": _flag("tx"),
    "LK": _flag("lock"),
    "FT": _flag("split"),
    "RT": _flag("rit"),
    "XT": _flag("xit"),
    "RO": _num("rit_offset"),
    "VX": _flag("vox"),
    "XF": _num("xfil"),
    "LN": _flag("linked"),
    "SB": _flag("sub_on"),
    "DV": _flag("diversity"),
    "DT": _num("data_mode"),
    "TM": _num("tx_meter"),  # 0 = SWR/RF, 1 = CMP/ALC
    "SW": _num("swr", 0.1),
    "CW": _num("pitch", 10),
    "AP": _flag("apf"),
    "ES": _flag("essb"),
    "MN": _num("menu"),
    "AI": _num("ai"),
    "K3": _num("k3mode"),
    "ID": _num("id"),
    "IF": lambda m: _p_if(m.data),
    "DS": lambda m: _p_ds(m.data),
    "DB": lambda m: {"db": m.data},
    "IC": lambda m: {"ic": decode_ic(m.data)},
    "BG": lambda m: {"bar": int(m.data[:2]), "bar_tx": m.data[2:3] == "T"},
    "FI": lambda m: {"if_center": 8_210_000 + int(m.data[:4])},
    "NL": lambda m: {"nb_dsp" + ("_b" if m.sub else ""): int(m.data[:2]),
                     "nb_if" + ("_b" if m.sub else ""): int(m.data[2:4])},
    "OM": lambda m: _p_om(m.data),
    "RV": lambda m: {"rev_" + m.data[:1]: m.data[1:]},
}


def parse(raw: str) -> dict[str, Any]:
    """Parse one response (without the ';') into state-field updates.

    Unknown, busy ('?') or malformed responses yield an empty dict.
    """
    m = split(raw)
    fn = _PARSERS.get(m.cmd)
    if fn is None:
        return {}
    try:
        return fn(m)
    except (ValueError, IndexError):
        return {}


# --- command formatting ------------------------------------------------------

def fmt_set(field: str, value: Any) -> str:
    """Build the SET command for a state field. Raises KeyError if unsupported."""
    v = value
    match field:
        case "vfo_a": return f"FA{int(v):011d};"
        case "vfo_b": return f"FB{int(v):011d};"
        case "mode": return f"MD{int(v)};"
        case "mode_b": return f"MD${int(v)};"
        case "bw": return f"BW{round(v / 10):04d};"
        case "bw_b": return f"BW${round(v / 10):04d};"
        case "shift": return f"IS {int(v):04d};"
        case "af": return f"AG{int(v):03d};"
        case "af_b": return f"AG${int(v):03d};"
        case "rf": return f"RG{int(v):03d};"
        case "rf_b": return f"RG${int(v):03d};"
        case "squelch": return f"SQ{int(v):03d};"
        case "mic": return f"MG{int(v):03d};"
        case "power": return f"PC{int(v):03d};"
        case "keyer_wpm": return f"KS{int(v):03d};"
        case "comp": return f"CP{int(v):03d};"
        case "mon": return f"ML{int(v):03d};"
        case "rit_offset": return f"RO{int(v):+05d};"
        case "rit": return f"RT{int(bool(v))};"
        case "xit": return f"XT{int(bool(v))};"
        case "nb": return f"NB{int(bool(v))};"
        case "preamp": return f"PA{int(v)};"
        case "att": return f"RA{int(v):02d};"
        case "ant": return f"AN{int(v)};"
        case "rx_ant": return f"AR{int(bool(v))};"
        case "lock": return f"LK{int(bool(v))};"
        case "vox": return f"VX{int(bool(v))};"
        case "band": return f"BN{int(v):02d};"
        case "agc": return f"GT{int(v):03d};"
        case "split": return "FT1;" if v else "FR0;"
    raise KeyError(field)
