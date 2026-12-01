"""P3 panadapter window. Shares K3 Panel's CAT link, or runs standalone with its own."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QSettings
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout,
                               QWidget)

from ..radio import Radio
from ..transport import SIM_PORT, available_ports
from .p3front import P3FrontPanel
from .panadapter import Panadapter


class P3Window(QWidget):
    def __init__(self, radio: Radio, shared: bool, step: Callable[[], int] | None = None) -> None:
        super().__init__()
        self.setWindowTitle("P3 Panadapter")
        self.setStyleSheet("P3Window { background: #6c7077; } QLabel { color: #f0f0f0; }")
        self.radio = radio
        self.shared = shared
        self.settings = QSettings("k3panel", "k3panel")
        self.pan = Panadapter(radio, self.settings, self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        if not shared:
            lay.addLayout(self._connection_bar())
        self.panel = P3FrontPanel(self.pan, step or (lambda: 10))
        lay.addWidget(self.panel, 1)
        geo = self.settings.value("p3/geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        else:
            self.resize(900, 640)

    def _connection_bar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(QLabel("K3 CAT port"))
        self.port_box = QComboBox()
        for name, desc in available_ports():
            self.port_box.addItem(f"{name}  {desc}".strip(), name)
        self.port_box.addItem("Simulator (no radio)", SIM_PORT)
        idx = self.port_box.findData(self.settings.value("port", ""))
        self.port_box.setCurrentIndex(max(0, idx))
        row.addWidget(self.port_box, 1)
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self.toggle_connect)
        row.addWidget(self.connect_btn)
        self.radio.connectionChanged.connect(self._on_connection)
        return row

    def toggle_connect(self) -> None:
        if self.radio.connected:
            self.radio.close()
        else:
            self.connect_btn.setText("Connecting…")
            self.radio.open(self.port_box.currentData(), int(self.settings.value("baud", 38400)))

    def connect_to(self, port: str) -> None:
        idx = self.port_box.findData(port)
        if idx < 0:
            self.port_box.addItem(port, port)
            idx = self.port_box.count() - 1
        self.port_box.setCurrentIndex(idx)
        self.toggle_connect()

    def _on_connection(self, up: bool, msg: str) -> None:
        self.connect_btn.setText("Disconnect" if up else "Connect")
        if not up and msg not in ("Disconnected", ""):
            QMessageBox.warning(self, "P3 Panadapter", msg)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        if not self.pan.running:
            self.pan.power(True)

    def closeEvent(self, e: QCloseEvent) -> None:
        self.settings.setValue("p3/geometry", self.saveGeometry())
        self.pan.close()
        if not self.shared:
            self.radio.close()
        super().closeEvent(e)
