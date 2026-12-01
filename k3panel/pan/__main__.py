"""Standalone panadapter: `python -m k3panel.pan [--port ttyUSB0|sim] [--sdr rsp|sim]`."""
from __future__ import annotations

import argparse
import signal
import sys

from PySide6.QtWidgets import QApplication

from ..kit.fonts import load_fonts
from ..radio import Radio
from ..transport import SIM_PORT
from .window import P3Window


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="k3panel.pan", description="P3-style panadapter for the K3")
    ap.add_argument("--port", help="K3 CAT port to connect at startup (or 'sim')")
    ap.add_argument("--sdr", choices=("rsp", "sim"), help="IQ source (default: last used, else rsp)")
    args, qt_args = ap.parse_known_args(argv)
    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("P3 Panadapter")
    load_fonts()
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    radio = Radio()
    win = P3Window(radio, shared=False)
    if args.sdr:
        win.pan.source_kind = args.sdr
    win.show()
    if args.port:
        win.connect_to(SIM_PORT if args.port.lower() in ("sim", "simulator") else args.port)
    code = app.exec()
    radio.close()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
