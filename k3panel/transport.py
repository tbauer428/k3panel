"""Byte transports: a real serial port (QSerialPort) and the in-process simulator."""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo

from .protocol import Framer
from .sim import SimK3

SIM_PORT = "Simulator"


def available_ports() -> list[tuple[str, str]]:
    """(port name, description) pairs, USB-serial adapters first."""
    ports = []
    for info in QSerialPortInfo.availablePorts():
        if not info.hasVendorIdentifier() and info.portName().startswith("ttyS"):
            continue  # legacy on-board UARTs, almost never the radio
        desc = info.description() or info.manufacturer() or ""
        ports.append((info.portName(), desc))
    ports.sort(key=lambda p: (not p[0].startswith(("ttyUSB", "ttyACM", "COM", "cu.")), p[0]))
    return ports


class Transport(QObject):
    received = Signal(bytes)
    error = Signal(str)

    def open(self) -> bool: raise NotImplementedError
    def close(self) -> None: raise NotImplementedError
    def write(self, data: bytes) -> None: raise NotImplementedError
    def backlog(self) -> int: return 0
    def flush(self, timeout_ms: int = 200) -> None: pass
    def describe(self) -> str: return ""


class SerialTransport(Transport):
    def __init__(self, port: str, baud: int, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._port = QSerialPort(self)
        self._port.setPortName(port)
        self._port.setBaudRate(baud)
        self._port.setDataBits(QSerialPort.DataBits.Data8)
        self._port.setParity(QSerialPort.Parity.NoParity)
        self._port.setStopBits(QSerialPort.StopBits.OneStop)
        self._port.setFlowControl(QSerialPort.FlowControl.NoFlowControl)
        self._port.readyRead.connect(lambda: self.received.emit(bytes(self._port.readAll().data())))
        self._port.errorOccurred.connect(self._on_error)
        self._baud = baud

    def _on_error(self, err: QSerialPort.SerialPortError) -> None:
        if err != QSerialPort.SerialPortError.NoError:
            self.error.emit(self._port.errorString())

    def open(self) -> bool:
        if not self._port.open(QSerialPort.OpenModeFlag.ReadWrite):
            self.error.emit(f"Can't open {self._port.portName()}: {self._port.errorString()}")
            return False
        # The K3's RTS/DTR lines can be configured as PTT/key; keep them low.
        self._port.setDataTerminalReady(False)
        self._port.setRequestToSend(False)
        self._port.clear()
        return True

    def close(self) -> None:
        if self._port.isOpen():
            self._port.close()

    def write(self, data: bytes) -> None:
        if self._port.isOpen():
            self._port.write(data)

    def backlog(self) -> int:
        return self._port.bytesToWrite()

    def flush(self, timeout_ms: int = 200) -> None:
        if self._port.isOpen():
            self._port.waitForBytesWritten(timeout_ms)

    def describe(self) -> str:
        return f"{self._port.portName()} @ {self._baud}"


class SimTransport(Transport):
    """Feeds commands to SimK3 and replies after a short, radio-like delay."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.sim = SimK3()
        self._framer = Framer()
        self._open = False

    def open(self) -> bool:
        self._open = True
        return True

    def close(self) -> None:
        self._open = False

    def write(self, data: bytes) -> None:
        if not self._open:
            return
        out = []
        for msg in self._framer.feed(data):
            try:
                out += self.sim.handle(msg)
            except (ValueError, IndexError):
                out.append("?")
        if out:
            payload = "".join(m + ";" for m in out).encode("latin-1")
            QTimer.singleShot(5, lambda: self._open and self.received.emit(payload))

    def describe(self) -> str:
        return "simulated K3"
