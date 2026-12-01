"""Bundled typefaces, so the panel looks the same on machines without Liberation fonts installed."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFontDatabase

FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"


def load_fonts() -> None:
    """Register the bundled Liberation Sans/Serif (SIL OFL 1.1). Call after the QApplication exists."""
    for ttf in sorted(FONT_DIR.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(ttf))
