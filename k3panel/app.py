"""Entry point: `python -m k3panel [--port ttyUSB0|sim] [--baud 38400]`."""
from __future__ import annotations

import argparse
import signal
import sys

from PySide6.QtWidgets import QApplication

from .kit.fonts import load_fonts
from .radio import Radio
from .transport import SIM_PORT
from .ui.theme import STYLE
from .ui.window import MainWindow


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="k3panel", description="Elecraft K3 front panel")
    ap.add_argument("--port", help="serial port to connect to at startup (or 'sim')")
    ap.add_argument("--baud", type=int, default=38400)
    args, qt_args = ap.parse_known_args(argv)

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("K3 Panel")
    load_fonts()
    app.setStyleSheet(STYLE)
    signal.signal(signal.SIGINT, lambda *_: app.quit())

    radio = Radio()
    win = MainWindow(radio)
    win.resize(1400, 640)
    win.show()
    if args.port:
        win.connect_to(SIM_PORT if args.port.lower() in ("sim", "simulator") else args.port, args.baud)
    code = app.exec()
    radio.close()
    return code
