"""Colors and stylesheet for the K3-style front panel."""

PANEL = "#26282b"        # front panel paint
PANEL_EDGE = "#151618"
SILK = "#e9e9e6"         # white silkscreen (tap legends)
AMBER = "#e8a33a"        # hold legends
READOUT = "#9fb3c8"

LCD_BG_TOP = "#f0bd55"
LCD_BG_BOT = "#d99a2b"
LCD_INK = "#2a1905"
LCD_GHOST = (70, 40, 0, 20)   # faint "off" segments, like a real transflective LCD

STYLE = f"""
QMainWindow, QMainWindow > QWidget {{ background: #6c7077; }}
QWidget#panel {{ border: 1px solid {PANEL_EDGE}; border-radius: 10px; }}
QLabel#silk {{ color: {SILK}; font-size: 10px; font-weight: 600; letter-spacing: 0.5px; }}
QLabel#hold {{ color: {AMBER}; font-size: 9px; font-weight: 600; min-height: 11px; }}
QLabel#readout {{ color: {READOUT}; font-size: 10px; font-family: monospace; min-height: 12px; }}
QLabel#brand {{ color: {SILK}; font-size: 20px; font-weight: 800; letter-spacing: 3px; }}
QLabel#model {{ color: {SILK}; font-size: 26px; font-weight: 300; }}
QPushButton#key {{
    color: {SILK}; font-size: 10px; font-weight: 700;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3c3f43, stop:1 #1d1e20);
    border: 1px solid #0b0b0c; border-radius: 4px; padding: 3px 4px;
}}
QPushButton#key:hover {{ border-color: #555a60; }}
QPushButton#key:pressed {{ background: #141516; padding-top: 4px; }}
QPushButton#key[danger="true"] {{ color: #ff8f80; }}
QToolBar {{ background: #2a2c30; border: none; spacing: 6px; padding: 4px; }}
QToolBar QLabel {{ color: #c8c8c8; }}
QStatusBar {{ background: #2a2c30; color: #b8b8b8; }}
QDockWidget {{ color: #ddd; }}
QPlainTextEdit {{ background: #111; color: #cfd8dc; font-family: monospace; font-size: 11px; }}
"""
