"""Main window: the painted K3 front panel, connection toolbar, and a raw CAT console."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDockWidget, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                               QToolBar, QVBoxLayout, QWidget)

from .. import protocol as P
from ..radio import Radio
from ..transport import SIM_PORT, available_ports
from .k3front import K3FrontPanel

BAUDS = (38400, 19200, 9600, 4800)
STEPS = ((1, "1 Hz"), (10, "10 Hz"), (50, "50 Hz"), (100, "100 Hz"), (1000, "1 kHz"))


def parse_freq(text: str) -> int | None:
    t = text.strip().lower().replace(",", "").replace(" ", "")
    try:
        if t.endswith("mhz"):
            return round(float(t[:-3]) * 1e6)
        if t.endswith("khz"):
            return round(float(t[:-3]) * 1e3)
        v = float(t)
    except ValueError:
        return None
    if v < 100:          # 14.074
        return round(v * 1e6)
    if v < 100_000:      # 14074 or 14074.5
        return round(v * 1e3)
    return round(v)      # Hz


class MainWindow(QMainWindow):
    def __init__(self, radio: Radio) -> None:
        super().__init__()
        self.radio = radio
        self.settings = QSettings("k3panel", "k3panel")
        self.setWindowTitle("K3 Panel")
        self.p3_window = None

        self._build_toolbar()
        self.panel = K3FrontPanel(radio, self._step, self._toggle_connect, self._freq_entry)
        outer = QWidget()
        lay = QVBoxLayout(outer)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.addWidget(self.panel)
        self.setCentralWidget(outer)
        self._build_console()
        self.status = QLabel("Not connected")
        self.info = QLabel("")
        self.statusBar().addWidget(self.status, 1)
        self.statusBar().addPermanentWidget(self.info)

        radio.connectionChanged.connect(self._on_connection)
        radio.updated.connect(self._on_update)
        radio.traffic.connect(self._on_traffic)

        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self._emergency_rx,
                  context=Qt.ShortcutContext.ApplicationShortcut)
        for key, steps in ((Qt.Key.Key_Up, 1), (Qt.Key.Key_Down, -1),
                           (Qt.Key.Key_PageUp, 10), (Qt.Key.Key_PageDown, -10)):
            QShortcut(QKeySequence(key), self.panel, activated=lambda s=steps: self._tune_a(s),
                      context=Qt.ShortcutContext.WindowShortcut)

        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)

    # -- construction --------------------------------------------------------
    def _build_toolbar(self) -> None:
        tb = QToolBar("Connection")
        tb.setObjectName("toolbar")
        tb.setMovable(False)
        self.addToolBar(tb)
        tb.addWidget(QLabel(" Port "))
        self.port_box = QComboBox()
        self.port_box.setMinimumWidth(220)
        tb.addWidget(self.port_box)
        tb.addAction(QAction("↻", self, toolTip="Rescan serial ports", triggered=self._fill_ports))
        tb.addWidget(QLabel(" Baud "))
        self.baud_box = QComboBox()
        for b in BAUDS:
            self.baud_box.addItem(str(b), b)
        self.baud_box.setCurrentIndex(max(0, self.baud_box.findData(int(self.settings.value("baud", 38400)))))
        tb.addWidget(self.baud_box)
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self._toggle_connect)
        tb.addWidget(self.connect_btn)
        tb.addSeparator()
        tb.addWidget(QLabel(" Tuning step "))
        self.step_box = QComboBox()
        for hz, name in STEPS:
            self.step_box.addItem(name, hz)
        self.step_box.setCurrentIndex(max(0, self.step_box.findData(int(self.settings.value("step", 10)))))
        self.step_box.setToolTip("VFO knob / wheel / arrow-key step. Shift+wheel = ×10.")
        tb.addWidget(self.step_box)
        tb.addSeparator()
        self.p3_action = QAction("P3 Panadapter", self, triggered=self._open_p3,
                                 toolTip="Open the P3-style panadapter window (SDRplay RSP on the IF)")
        tb.addAction(self.p3_action)
        self.console_action = QAction("Console", self, checkable=True)
        tb.addAction(self.console_action)
        self._fill_ports()

    def _fill_ports(self) -> None:
        current = self.port_box.currentData() or self.settings.value("port", "")
        self.port_box.clear()
        for name, desc in available_ports():
            self.port_box.addItem(f"{name}  {desc}".strip(), name)
        self.port_box.addItem("Simulator (no radio)", SIM_PORT)
        idx = self.port_box.findData(current)
        self.port_box.setCurrentIndex(idx if idx >= 0 else 0)

    def _build_console(self) -> None:
        dock = QDockWidget("CAT console", self)
        dock.setObjectName("console")
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        self.console = QPlainTextEdit(readOnly=True)
        self.console.setMaximumBlockCount(3000)
        lay.addWidget(self.console)
        row = QHBoxLayout()
        self.cmd_line = QLineEdit(placeholderText="Send raw command(s), e.g. FA;  MD;  KYW CQ CQ;")
        self.cmd_line.returnPressed.connect(self._send_raw)
        self.show_polls = QCheckBox("Show polling")
        row.addWidget(self.cmd_line, 1)
        row.addWidget(self.show_polls)
        lay.addLayout(row)
        dock.setWidget(w)
        dock.hide()
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
        self.console_action.toggled.connect(dock.setVisible)
        dock.visibilityChanged.connect(self.console_action.setChecked)

    # -- connection ------------------------------------------------------------
    def _toggle_connect(self) -> None:
        if self.radio.connected or self.connect_btn.text() == "Cancel":
            self.panel.release_rev()
            self.radio.close()
            self.connect_btn.setText("Connect")
            self.status.setText("Disconnected")
            return
        port = self.port_box.currentData()
        baud = self.baud_box.currentData()
        self.settings.setValue("port", port)
        self.settings.setValue("baud", baud)
        self.status.setText(f"Connecting to {port}…")
        self.connect_btn.setText("Cancel")
        self.radio.open(port, baud)

    def connect_to(self, port: str, baud: int) -> None:
        idx = self.port_box.findData(port)
        if idx < 0:
            self.port_box.addItem(port, port)
            idx = self.port_box.count() - 1
        self.port_box.setCurrentIndex(idx)
        self.baud_box.setCurrentIndex(max(0, self.baud_box.findData(baud)))
        self._toggle_connect()

    def _on_connection(self, up: bool, msg: str) -> None:
        self.connect_btn.setText("Disconnect" if up else "Connect")
        self.status.setText(f"Connected: {msg}" if up else msg)
        if not up and msg not in ("Disconnected", ""):
            QMessageBox.warning(self, "K3 Panel", msg)
        self._on_update({})

    def _on_update(self, _upd: dict) -> None:
        s = self.radio.state
        if not self.radio.connected or "id" not in s:
            self.info.setText("")
            return
        opts = ", ".join(P.OPTION_NAMES[o] for o in P.OPTION_LETTERS if o in s.get("options", ()))
        radio = "K3S" if "R" in s.get("options", ()) else "K3"
        self.info.setText(f"{radio} · MCU {s.get('rev_M', '?')} · DSP {s.get('rev_D', '?')}"
                          f"{' · ' + opts if opts else ''}")

    def _on_traffic(self, direction: str, text: str, poll: bool) -> None:
        if not self.console.isVisible() or (poll and not self.show_polls.isChecked()):
            return
        shown = "".join(c if 32 <= ord(c) < 127 else f"\\x{ord(c):02x}" for c in text)
        self.console.appendPlainText(f"{direction} {shown}")

    # -- actions ----------------------------------------------------------------
    def _step(self) -> int:
        return int(self.step_box.currentData())

    def _tune_a(self, steps: int) -> None:
        if self.radio.connected:
            self.radio.tune_a(steps, self._step())

    def _freq_entry(self, which: str) -> None:
        if not self.radio.connected:
            return
        field = "vfo_a" if which == "a" else "vfo_b"
        cur = self.radio.state.get(field, 0)
        text, ok = QInputDialog.getText(self, "Frequency", f"VFO {which.upper()} (MHz, kHz or Hz):",
                                        text=f"{cur / 1000:.2f}")
        if ok and (hz := parse_freq(text)):
            self.radio.set(field, hz, coalesce=False)

    def _send_raw(self) -> None:
        text = self.cmd_line.text()
        if text.strip():
            self.radio.send(text)
            self.cmd_line.clear()

    def _emergency_rx(self) -> None:
        if self.radio.connected:
            self.radio.emergency_rx()
            self.status.setText("RX forced (Esc)")

    def _open_p3(self) -> None:
        try:
            from ..pan.window import P3Window
        except ImportError as e:
            QMessageBox.warning(self, "K3 Panel", f"Panadapter unavailable: {e}")
            return
        if self.p3_window is None:
            self.p3_window = P3Window(self.radio, shared=True, step=self._step)
        self.p3_window.show()
        self.p3_window.raise_()
        self.p3_window.activateWindow()

    def closeEvent(self, e: QCloseEvent) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("step", self._step())
        if self.p3_window is not None:
            self.p3_window.close()
        self.panel.release_rev()
        self.radio.close()
        super().closeEvent(e)
