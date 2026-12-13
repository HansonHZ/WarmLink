from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field

import serial
from serial.tools import list_ports
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from .protocol import FrameParser, HostFrame

log = logging.getLogger(__name__)

NATIVE_USB_VIDS = {"303A"}  # Espressif native USB-CDC
BRIDGE_VIDS = {"1A86", "10C4", "0403", "067B", "2341", "2E8A", "0483"}


@dataclass(slots=True)
class PortInfo:
    device: str
    description: str
    hwid: str
    kind: str = "unknown"  # uart / usb / unknown
    serial_number: str = ""

    @property
    def label(self) -> str:
        if self.kind == "usb":
            return f"{self.device} · 原生 USB"
        if self.kind == "uart":
            desc = self.description.strip() or "USB 串口"
            if len(desc) > 24:
                desc = desc[:23] + "…"
            return f"{self.device} · {desc}"
        return f"{self.device} · 串口"


def classify_port(hwid: str, description: str = "") -> str:
    upper = (hwid or "").upper()
    if "VID:PID=303A" in upper or "ESP32" in (description or "").upper():
        return "usb"
    for vid in BRIDGE_VIDS:
        if f"VID:PID={vid}" in upper:
            return "uart"
    for vid in NATIVE_USB_VIDS:
        if f"VID:PID={vid}" in upper:
            return "usb"
    return "unknown"


def scan_ports() -> list[PortInfo]:
    result: list[PortInfo] = []
    for item in sorted(list_ports.comports(), key=lambda p: _natural_key(p.device)):
        if item.device.upper().startswith("COM") or item.device.startswith("/dev/"):
            result.append(
                PortInfo(
                    device=item.device,
                    description=item.description or "",
                    hwid=item.hwid or "",
                    kind=classify_port(item.hwid or "", item.description or ""),
                    serial_number=item.serial_number or "",
                )
            )
    return result


def _natural_key(value: str) -> tuple:
    parts = []
    number = ""
    for char in value:
        if char.isdigit():
            number += char
        else:
            if number:
                parts.append((0, int(number)))
                number = ""
            parts.append((1, char.lower()))
    if number:
        parts.append((0, int(number)))
    return tuple(parts)


@dataclass
class LinkStats:
    rx_bytes: int = 0
    tx_bytes: int = 0
    rx_rate: float = 0.0
    tx_rate: float = 0.0
    started: float = field(default_factory=time.monotonic)
    _last_rx: int = 0
    _last_tx: int = 0
    _last_tick: float = field(default_factory=time.monotonic)

    def tick(self) -> dict[str, float]:
        now = time.monotonic()
        elapsed = max(0.001, now - self._last_tick)
        self.rx_rate = (self.rx_bytes - self._last_rx) / elapsed
        self.tx_rate = (self.tx_bytes - self._last_tx) / elapsed
        self._last_rx = self.rx_bytes
        self._last_tx = self.tx_bytes
        self._last_tick = now
        return {
            "rx_rate": self.rx_rate,
            "tx_rate": self.tx_rate,
            "rx_bytes": self.rx_bytes,
            "tx_bytes": self.tx_bytes,
            "uptime": now - self.started,
        }


class SerialTransport(QObject):
    """Owns a pyserial port and pumps it from the Qt event loop.

    Writes are queued and bounded so a 50 MB file transfer can never block the
    UI for the duration of a blocking serial write.
    """

    frames_received = pyqtSignal(object)  # list[HostFrame]
    state_changed = pyqtSignal(str, str)  # state, detail
    error = pyqtSignal(str)
    stats_changed = pyqtSignal(object)

    MAX_OUTSTANDING = 4096

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._serial: serial.Serial | None = None
        self._parser = FrameParser()
        self._port = ""
        self._baud = 921600
        self._high: deque[bytes] = deque()
        self._low: deque[bytes] = deque()
        self._writer_cond = threading.Condition()
        self._writer: threading.Thread | None = None
        self._writer_stop = True
        self._reader: threading.Thread | None = None
        self._reader_stop = threading.Event()
        self._reader_stop.set()
        self._stats = LinkStats()
        self._last_stats_emit = 0.0
        self._last_rx_time = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._on_tick)

    @property
    def is_open(self) -> bool:
        return bool(self._serial and self._serial.is_open)

    @property
    def port(self) -> str:
        return self._port

    @property
    def baud(self) -> int:
        return self._baud

    @property
    def last_rx_age(self) -> float:
        return time.monotonic() - self._last_rx_time if self._last_rx_time else 999.0

    @property
    def queued_frames(self) -> int:
        return len(self._high) + len(self._low)

    def open(self, port: str, baud: int = 921600) -> bool:
        self.close(emit=False)
        self._parser.reset()
        self._high.clear()
        self._low.clear()
        self._stats = LinkStats()
        self._last_rx_time = 0.0
        self.state_changed.emit("opening", f"正在打开 {port} …")
        try:
            handle = serial.Serial()
            handle.port = port
            handle.baudrate = int(baud)
            handle.bytesize = serial.EIGHTBITS
            handle.parity = serial.PARITY_NONE
            handle.stopbits = serial.STOPBITS_ONE
            handle.timeout = 0.02
            handle.write_timeout = 0.5
            handle.xonxoff = False
            handle.rtscts = False
            handle.dsrdtr = False
            handle.exclusive = True
            handle.open()
            try:
                handle.dtr = False
                handle.rts = False
            except (OSError, serial.SerialException):
                pass
            self._serial = handle
            self._port = port
            self._baud = int(baud)
            self._start_writer()
            self._start_reader()
            self._timer.start()
            self.state_changed.emit("open", f"{port} 已打开 · {baud} baud")
            log.info("serial opened %s @ %s", port, baud)
            return True
        except (OSError, serial.SerialException) as exc:
            msg = f"无法打开 {port}：{exc}"
            log.warning(msg)
            self.state_changed.emit("error", msg)
            self.error.emit(msg)
            return False

    def close(self, *, emit: bool = True) -> None:
        self._timer.stop()
        self._stop_reader()
        self._stop_writer()
        if self._serial is not None:
            try:
                self._serial.close()
            except Exception:  # noqa: BLE001 - a closing port must not crash us
                pass
            self._serial = None
        self._high.clear()
        self._low.clear()
        if emit and self._port:
            self.state_changed.emit("closed", "串口已关闭")
            log.info("serial closed %s", self._port)

    def _start_writer(self) -> None:
        with self._writer_cond:
            self._writer_stop = False
        self._writer = threading.Thread(
            target=self._writer_loop, name="warmlink-serial-writer", daemon=True
        )
        self._writer.start()

    def _stop_writer(self) -> None:
        thread = self._writer
        if thread is None:
            return
        with self._writer_cond:
            self._writer_stop = True
            self._writer_cond.notify_all()
        thread.join(timeout=2.0)
        self._writer = None

    def _start_reader(self) -> None:
        self._reader_stop.clear()
        self._reader = threading.Thread(
            target=self._reader_loop, name="warmlink-serial-reader", daemon=True
        )
        self._reader.start()

    def _stop_reader(self) -> None:
        self._reader_stop.set()
        thread = self._reader
        if thread is not None:
            thread.join(timeout=0.5)
        self._reader = None

    def _reader_loop(self) -> None:
        """Read the port continuously on a blocking worker.

        Windows exposes USB CDC data in small chunks (often 64 B).  Polling
        ``in_waiting`` from the 5 ms Qt timer only picked up one chunk per tick,
        which capped USB at roughly 64 B / 5 ms ≈ 12.8 KB/s no matter how large
        the transfer window was.  A dedicated blocking reader consumes chunks
        as the driver releases them and leaves the Qt thread for UI/ACK work.
        """
        while not self._reader_stop.is_set():
            handle = self._serial
            if handle is None:
                return
            try:
                waiting = handle.in_waiting
                data = handle.read(waiting if waiting else 1)
            except (OSError, serial.SerialException) as exc:
                if self._reader_stop.is_set():
                    return
                msg = f"串口读取中断：{exc}"
                log.warning(msg)
                self.error.emit(msg)
                self.state_changed.emit("error", msg)
                self._reader_stop.set()
                return
            except Exception as exc:  # noqa: BLE001 - reader must not die silently
                if self._reader_stop.is_set():
                    return
                log.exception("serial reader failed")
                self.error.emit(f"串口读取异常：{exc}")
                self._reader_stop.set()
                return
            if not data:
                continue
            self._stats.rx_bytes += len(data)
            self._last_rx_time = time.monotonic()
            try:
                frames = self._parser.feed(data)
            except Exception as exc:  # noqa: BLE001 - parser must not kill reader
                log.exception("serial parser failed")
                self.error.emit(f"串口协议解析异常：{exc}")
                continue
            if frames:
                self.frames_received.emit(frames)

    def _writer_loop(self) -> None:
        """Drain the frame queue continuously.

        pyserial's ``write`` is blocking once the OS pipe is full.  Doing it on
        the Qt thread froze the 5 ms read/ACK timer for up to 80 ms per burst,
        which capped 921600-baud transfers near 20 KB/s.  A dedicated writer
        keeps reads and ACKs flowing while the UART is busy.

        Frames are coalesced into one ``write``.  Windows USB CDC charges a
        per-write scheduling cost; writing four 512 B file frames one by one
        made USB slower than 921600-baud UART even though the bus is faster.
        """
        while True:
            with self._writer_cond:
                while not self._writer_stop and not self._high and not self._low:
                    self._writer_cond.wait(0.2)
                if self._writer_stop:
                    return
                # Let the current burst (file window) accumulate, then write it
                # as one buffer instead of one USB transfer per frame.
                if not self._writer_stop:
                    self._writer_cond.wait(0.001)
                frames: list[bytes] = []
                total = 0
                while self._high and len(frames) < 32:
                    frame = self._high.popleft()
                    frames.append(frame)
                    total += len(frame)
                while self._low and len(frames) < 32 and total < 65536:
                    frame = self._low.popleft()
                    frames.append(frame)
                    total += len(frame)
            if not frames:
                continue
            handle = self._serial
            if handle is None:
                return
            try:
                started = time.perf_counter()
                handle.write(b"".join(frames))
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                if elapsed_ms > 50.0:
                    log.info("serial write %d bytes took %.1f ms", total, elapsed_ms)
                self._stats.tx_bytes += total
            except (OSError, serial.SerialException) as exc:
                if not self._writer_stop:
                    msg = f"串口发送中断：{exc}"
                    log.warning(msg)
                    self.error.emit(msg)
                    self.state_changed.emit("error", msg)
                return

    def send_frame(self, frame: bytes, *, high_priority: bool = False) -> None:
        if not self.is_open:
            return
        with self._writer_cond:
            if len(self._high) + len(self._low) > 4000:
                # Keep memory bounded if the peer disappears mid-transfer.
                if high_priority:
                    if self._low:
                        self._low.popleft()
                else:
                    return
            if high_priority:
                self._high.append(bytes(frame))
            else:
                self._low.append(bytes(frame))
            self._writer_cond.notify()

    def _on_tick(self) -> None:
        # Reads are handled by the dedicated reader thread; this timer only
        # publishes rates and keeps the UI's link stats fresh.
        now = time.monotonic()
        if now - self._last_stats_emit >= 0.5:
            self._last_stats_emit = now
            self.stats_changed.emit(self._stats.tick())
