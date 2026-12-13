from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from .protocol import (
    APP_FILE_ACK,
    APP_FILE_BEGIN,
    APP_FILE_CANCEL,
    APP_FILE_CHUNK,
    APP_FILE_END,
    FLAG_ACK,
)

log = logging.getLogger(__name__)

CHUNK_SIZE = 512
RECV_IDLE_SEC = 10.0
# Keep a pipelined window: it hides the per-frame host/ACK latency that dominates
# 512 B stop-and-wait transfers.  24 * ~537 B host frames is still below the
# firmware's 16384 B RX buffer, and 24 * 3 fragments is below the 192-deep radio
# TX queue.
WINDOW = 24
ACK_EVERY = 24
SEND_TIMEOUT = 3.0
MAX_RETRIES = 10
# part is a uint16 on the wire, and each part carries CHUNK_SIZE bytes.
MAX_FILE_BYTES = 0xFFFF * CHUNK_SIZE


def human_size(value: float) -> str:
    value = float(max(0, value))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def safe_filename(name: str) -> str:
    # Do not use Path(name).name here: on Windows a colon is parsed as a
    # drive separator, turning "a:b.zip" into "b.zip".
    name = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if not name or name in {".", ".."}:
        name = "received.bin"
    if len(name) > 160:
        stem, suffix = os.path.splitext(name)
        name = stem[: 160 - len(suffix)] + suffix
    return name


def unique_path(directory: Path, name: str) -> Path:
    path = directory / name
    if not path.exists():
        return path
    stem, suffix = os.path.splitext(name)
    for index in range(1, 10_000):
        candidate = directory / f"{stem} ({index}){suffix}"
        if not candidate.exists():
            return candidate
    return directory / f"{stem}-{secrets.token_hex(3)}{suffix}"


class _HashJob(QObject):
    finished = pyqtSignal(str, str)
    failed = pyqtSignal(str, str)


@dataclass
class SendState:
    transfer_id: str
    path: Path
    name: str
    size: int
    sha256: str = ""
    total_parts: int = 0
    base: int = 0
    next_part: int = 0
    accepted: bool = False
    end_sent: bool = False
    done: bool = False
    last_ack: float = field(default_factory=time.monotonic)
    last_progress: float = field(default_factory=time.monotonic)
    retries: int = 0
    started: float = field(default_factory=time.monotonic)
    last_bytes: int = 0
    last_time: float = field(default_factory=time.monotonic)
    speed: float = 0.0
    hash_job: _HashJob | None = None
    canceled: bool = False

    @property
    def done_bytes(self) -> int:
        return min(self.size, self.base * CHUNK_SIZE)


@dataclass
class RecvState:
    transfer_id: str
    name: str
    size: int
    sha256: str
    total_parts: int
    expected: int = 0
    received: int = 0
    hasher: Any = field(default_factory=hashlib.sha256)
    temp_path: Path | None = None
    final_path: Path | None = None
    file_handle: Any = None
    started: float = field(default_factory=time.monotonic)
    last_progress: float = field(default_factory=time.monotonic)
    last_ack_count: int = 0
    last_bytes: int = 0
    last_time: float = field(default_factory=time.monotonic)
    speed: float = 0.0
    canceled: bool = False


class TransferManager(QObject):
    """Go-back-N file transfer over the already reliable-ish serial link."""

    send_started = pyqtSignal(object)
    send_progress = pyqtSignal(object)
    send_done = pyqtSignal(object)
    send_error = pyqtSignal(object)
    recv_offer = pyqtSignal(object)
    recv_progress = pyqtSignal(object)
    recv_done = pyqtSignal(object)
    recv_error = pyqtSignal(object)

    def __init__(
        self,
        send_frame: Callable[..., None],
        receive_dir: str | Path,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._send_frame = send_frame
        self._receive_dir = Path(receive_dir)
        self._receive_dir.mkdir(parents=True, exist_ok=True)
        self._sends: dict[str, SendState] = {}
        self._recvs: dict[str, RecvState] = {}
        self._recv_timer = QTimer(self)
        self._recv_timer.setInterval(1000)
        self._recv_timer.timeout.connect(self._reap_stale_receives)
        self._recv_timer.start()

    def _reap_stale_receives(self) -> None:
        now = time.monotonic()
        for transfer_id, state in list(self._recvs.items()):
            if state.canceled:
                continue
            if now - state.last_progress > RECV_IDLE_SEC:
                self._abort_recv(
                    transfer_id,
                    "接收超时：10 秒没有收到新分片，已释放旧传输，可重新发送",
                )

    def set_receive_dir(self, directory: str | Path) -> None:
        target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        self._receive_dir = target

    @property
    def receive_dir(self) -> Path:
        return self._receive_dir

    # ------------------------------------------------------------------ send
    def start_send(self, path: str | Path) -> str | None:
        source = Path(path)
        if not source.is_file():
            self.send_error.emit({"error": "文件不存在", "name": source.name})
            return None
        try:
            size = source.stat().st_size
        except OSError as exc:
            self.send_error.emit({"error": str(exc), "name": source.name})
            return None
        if size > MAX_FILE_BYTES:
            self.send_error.emit(
                {
                    "error": f"文件超过 {human_size(MAX_FILE_BYTES)} 上限（协议 part 为 16 位）",
                    "name": source.name,
                }
            )
            return None
        transfer_id = secrets.token_hex(8)
        state = SendState(
            transfer_id=transfer_id,
            path=source,
            name=source.name,
            size=size,
            total_parts=max(1, math.ceil(size / CHUNK_SIZE)),
        )
        self._sends[transfer_id] = state
        self.send_started.emit(
            {"transfer_id": transfer_id, "name": state.name, "size": size, "state": "hashing"}
        )
        job = _HashJob()
        state.hash_job = job
        job.finished.connect(self._on_hash_finished)
        job.failed.connect(self._on_hash_failed)

        def work() -> None:
            try:
                digest = hashlib.sha256()
                with source.open("rb") as handle:
                    while chunk := handle.read(1024 * 1024):
                        digest.update(chunk)
                job.finished.emit(digest.hexdigest(), transfer_id)
            except OSError as exc:
                job.failed.emit(str(exc), transfer_id)

        threading.Thread(target=work, name="warmlink-hash", daemon=True).start()
        return transfer_id

    def _on_hash_finished(self, digest: str, transfer_id: str) -> None:
        current = self._sends.get(transfer_id)
        if current is None or current.canceled:
            return
        current.sha256 = digest
        current.last_ack = time.monotonic()
        self._send_begin(current)

    def _on_hash_failed(self, message: str, transfer_id: str) -> None:
        self._fail_send(transfer_id, f"读取文件失败：{message}")

    def _send_begin(self, state: SendState) -> None:
        self._send_frame(
            APP_FILE_BEGIN,
            {
                "transfer_id": state.transfer_id,
                "name": state.name,
                "size": state.size,
                "sha256": state.sha256,
                "chunk_size": CHUNK_SIZE,
                "parts": state.total_parts,
            },
            b"",
            0,
            True,
            0,
            1,
        )
        self._emit_send(state, "waiting", 0.0)
        log.info("file offer %s (%s bytes)", state.name, state.size)

    def cancel_send(self, transfer_id: str) -> None:
        state = self._sends.get(transfer_id)
        if state is None:
            return
        state.canceled = True
        self._send_frame(APP_FILE_CANCEL, {"transfer_id": transfer_id}, b"", 0, False, 0, 1)
        self._sends.pop(transfer_id, None)
        self.send_error.emit({"transfer_id": transfer_id, "name": state.name, "error": "已取消"})

    def _fail_send(self, transfer_id: str, message: str) -> None:
        state = self._sends.pop(transfer_id, None)
        if state is not None:
            state.canceled = True
            self.send_error.emit(
                {"transfer_id": transfer_id, "name": state.name, "error": message}
            )

    def _send_chunk(self, state: SendState, part: int) -> None:
        offset = part * CHUNK_SIZE
        try:
            with state.path.open("rb") as handle:
                handle.seek(offset)
                data = handle.read(CHUNK_SIZE)
        except OSError as exc:
            self._fail_send(state.transfer_id, f"读取文件失败：{exc}")
            return
        if not data and state.size > 0:
            self._fail_send(state.transfer_id, "文件在传输过程中变短了")
            return
        self._send_frame(
            APP_FILE_CHUNK,
            {"transfer_id": state.transfer_id, "offset": offset},
            data,
            FLAG_ACK if part == state.total_parts - 1 else 0,
            False,
            part,
            state.total_parts,
        )
        if part == 0 or part % 64 == 0:
            log.info(
                "file chunk tx %s part=%d/%d bytes=%d",
                state.transfer_id,
                part + 1,
                state.total_parts,
                len(data),
            )

    def _pump_send(self, state: SendState) -> None:
        if state.done or state.canceled:
            return
        now = time.monotonic()
        if not state.accepted:
            # The offer itself is not covered by a transfer-level ACK retry
            # loop, so retry BEGIN here as well.  Without this a dropped
            # offer leaves the card stuck at “等待接收” forever.
            if now - state.last_ack > SEND_TIMEOUT:
                state.last_ack = now
                state.retries += 1
                if state.retries > MAX_RETRIES:
                    self._fail_send(state.transfer_id, "对端未响应文件请求")
                else:
                    self._send_begin(state)
            return
        if state.next_part > state.base and now - state.last_ack > SEND_TIMEOUT:
            # The receiver never acknowledged the in-flight chunk.  Re-send
            # the first unacknowledged chunk; the receiver is idempotent and
            # will ACK it again.
            if state.base >= state.total_parts:
                return
            state.retries += 1
            if state.retries > MAX_RETRIES:
                self._fail_send(state.transfer_id, "对端未确认文件分片")
                return
            state.last_ack = now
            self._send_chunk(state, state.base)
            return
        sent_this_tick = 0
        while (
            state.next_part < state.total_parts
            and state.next_part < state.base + WINDOW
            and sent_this_tick < WINDOW
        ):
            self._send_chunk(state, state.next_part)
            state.next_part += 1
            sent_this_tick += 1
        if state.next_part >= state.total_parts and state.base >= state.total_parts:
            if not state.end_sent:
                state.end_sent = True
                state.last_ack = now
                self._send_frame(
                    APP_FILE_END,
                    {
                        "transfer_id": state.transfer_id,
                        "sha256": state.sha256,
                        "size": state.size,
                    },
                    b"",
                    0,
                    False,
                    0,
                    1,
                )
            elif now - state.last_ack > SEND_TIMEOUT:
                state.last_ack = now
                state.retries += 1
                if state.retries > MAX_RETRIES:
                    self._fail_send(state.transfer_id, "对端未确认文件完成")
                else:
                    self._send_frame(
                        APP_FILE_END,
                        {"transfer_id": state.transfer_id, "sha256": state.sha256, "size": state.size},
                        b"",
                        0,
                        False,
                        0,
                        1,
                    )
            return
        if state.base < state.next_part and now - state.last_ack > SEND_TIMEOUT:
            # Go back to the first unacknowledged chunk.
            state.last_ack = now
            state.retries += 1
            if state.retries > MAX_RETRIES:
                self._fail_send(state.transfer_id, "传输超时，对端未响应")
                return
            state.next_part = state.base
            state.last_progress = now
            log.debug("retransmit %s from %s", state.name, state.base)

    def _emit_send(self, state: SendState, phase: str, speed: float) -> None:
        done = state.done_bytes
        elapsed = max(0.001, time.monotonic() - state.started)
        pct = 100.0 if state.size == 0 else done * 100.0 / state.size
        eta = (state.size - done) / speed if speed > 1 else 0.0
        self.send_progress.emit(
            {
                "transfer_id": state.transfer_id,
                "name": state.name,
                "size": state.size,
                "done": done,
                "percent": min(100.0, pct),
                "speed": speed,
                "eta": eta,
                "phase": phase,
                "elapsed": elapsed,
            }
        )

    # ---------------------------------------------------------------- receive
    def handle_frame(self, kind: int, frame_id: int, part: int, parts: int, payload: dict, data: bytes) -> None:
        if kind == APP_FILE_ACK:
            self._on_file_ack(payload)
        elif kind == APP_FILE_BEGIN:
            self._on_begin(payload)
        elif kind == APP_FILE_CHUNK:
            self._on_chunk(payload, data, part, parts)
        elif kind == APP_FILE_END:
            self._on_end(payload)
        elif kind == APP_FILE_CANCEL:
            self._on_cancel(payload)

    def _on_file_ack(self, payload: dict[str, Any]) -> None:
        transfer_id = str(payload.get("transfer_id", ""))
        state = self._sends.get(transfer_id)
        if state is None:
            return
        status = str(payload.get("status", "progress"))
        if status == "accept":
            if state.accepted:
                # Duplicate/late accept copies must not rewind progress.
                return
            state.accepted = True
            state.base = int(payload.get("next", 0) or 0)
            state.next_part = state.base
            state.retries = 0
            state.last_ack = time.monotonic()
            log.info("file accept rx %s next=%s", transfer_id, state.base)
            self._emit_send(state, "sending", 0.0)
            # Do not rely only on the 25 ms ticker: start the first chunk
            # immediately so a busy UI thread cannot leave the transfer idle.
            self._pump_send(state)
            return
        if status == "progress":
            nxt = int(payload.get("next", state.base) or 0)
            if nxt > state.base:
                state.base = min(nxt, state.total_parts)
                state.retries = 0
                state.last_ack = time.monotonic()
                now = time.monotonic()
                elapsed = now - state.last_time
                if elapsed >= 0.2:
                    state.speed = (state.base - state.last_bytes) * CHUNK_SIZE / elapsed
                    state.last_bytes = state.base
                    state.last_time = now
                    self._emit_send(state, "sending", max(0.0, state.speed))
                self._pump_send(state)
            return
        if status == "complete":
            if state.done:
                return
            state.done = True
            state.base = state.total_parts
            state.next_part = state.total_parts
            self._sends.pop(transfer_id, None)
            self._emit_send(state, "done", state.speed)
            self.send_done.emit(
                {
                    "transfer_id": transfer_id,
                    "name": state.name,
                    "size": state.size,
                    "path": str(state.path),
                    "elapsed": time.monotonic() - state.started,
                }
            )
            log.info("file sent %s", state.name)
            return
        if status in {"error", "nack"}:
            message = str(payload.get("error", "对端拒绝接收"))
            if status == "nack":
                state.base = int(payload.get("next", 0) or 0)
                state.next_part = state.base
                state.last_ack = time.monotonic()
                return
            self._fail_send(transfer_id, message)

    def _on_begin(self, payload: dict[str, Any]) -> None:
        transfer_id = str(payload.get("transfer_id", ""))
        if not transfer_id:
            return
        existing = self._recvs.get(transfer_id)
        if existing is not None and time.monotonic() - existing.last_progress > RECV_IDLE_SEC:
            self._abort_recv(transfer_id, "旧传输超时，已释放")
            existing = None
        if existing is not None:
            # BEGIN is repeated when the sender misses the first accept ACK.
            # Re-ack it instead of silently ignoring the retry.
            self._send_accept(existing)
            return
        name = safe_filename(str(payload.get("name", "received.bin")))
        try:
            size = int(payload.get("size", 0))
            total_parts = max(1, int(payload.get("parts", math.ceil(size / CHUNK_SIZE))))
        except (TypeError, ValueError):
            self._send_file_ack(transfer_id, "error", error="文件元数据无效")
            return
        if size < 0 or total_parts > 0xFFFF:
            self._send_file_ack(transfer_id, "error", error="文件尺寸无效或超过单文件上限")
            return
        sha256 = str(payload.get("sha256", ""))
        final_path = unique_path(self._receive_dir, name)
        temp_path = final_path.with_name(final_path.name + ".warmlink-part")
        try:
            handle = temp_path.open("wb")
        except OSError as exc:
            self._send_file_ack(transfer_id, "error", error=f"无法创建文件：{exc}")
            return
        state = RecvState(
            transfer_id=transfer_id,
            name=final_path.name,
            size=size,
            sha256=sha256,
            total_parts=total_parts,
            temp_path=temp_path,
            final_path=final_path,
            file_handle=handle,
        )
        self._recvs[transfer_id] = state
        self._send_accept(state)
        log.info("file accept %s (%s bytes, %s parts)", state.name, size, total_parts)
        self.recv_offer.emit(
            {
                "transfer_id": transfer_id,
                "name": state.name,
                "size": size,
                "parts": total_parts,
                "from": payload.get("from", ""),
            }
        )
        log.info("receiving %s (%s bytes)", state.name, size)

    def _on_chunk(self, payload: dict[str, Any], data: bytes, part: int, parts: int) -> None:
        transfer_id = str(payload.get("transfer_id", ""))
        state = self._recvs.get(transfer_id)
        if state is None:
            return
        if state.canceled:
            return
        if part == state.expected:
            try:
                state.file_handle.write(data)
            except OSError as exc:
                self._abort_recv(transfer_id, f"写入文件失败：{exc}")
                return
            if part == 0 or part % 64 == 0:
                log.info(
                    "file chunk rx %s part=%d/%d bytes=%d",
                    transfer_id,
                    part + 1,
                    state.total_parts,
                    len(data),
                )
            state.hasher.update(data)
            state.received += len(data)
            state.expected += 1
            now = time.monotonic()
            if (
                state.expected - state.last_ack_count >= ACK_EVERY
                or state.expected >= state.total_parts
                or now - state.last_progress > 0.35
            ):
                self._send_file_ack(transfer_id, "progress", next=state.expected)
                state.last_ack_count = state.expected
                state.last_progress = now
                elapsed = now - state.last_time
                if elapsed >= 0.25:
                    state.speed = (state.received - state.last_bytes) / elapsed
                    state.last_bytes = state.received
                    state.last_time = now
                self._emit_recv(state)
        elif part < state.expected:
            self._send_file_ack(transfer_id, "progress", next=state.expected)
        else:
            # Gap: ask the sender to go back to the first missing chunk.
            self._send_file_ack(transfer_id, "progress", next=state.expected, missing=part)

    def _on_end(self, payload: dict[str, Any]) -> None:
        transfer_id = str(payload.get("transfer_id", ""))
        state = self._recvs.get(transfer_id)
        if state is None:
            return
        if state.expected < state.total_parts:
            self._send_file_ack(transfer_id, "progress", next=state.expected)
            return
        try:
            state.file_handle.flush()
            os.fsync(state.file_handle.fileno())
            state.file_handle.close()
        except OSError as exc:
            self._abort_recv(transfer_id, f"关闭文件失败：{exc}")
            return
        digest = state.hasher.hexdigest()
        expected_hash = str(payload.get("sha256") or state.sha256)
        if expected_hash and digest.lower() != expected_hash.lower():
            self._abort_recv(transfer_id, "SHA-256 校验失败，文件已损坏")
            return
        if state.received != state.size:
            self._abort_recv(transfer_id, f"文件长度不一致：{state.received}/{state.size}")
            return
        try:
            assert state.temp_path and state.final_path
            os.replace(state.temp_path, state.final_path)
        except OSError as exc:
            self._abort_recv(transfer_id, f"保存文件失败：{exc}")
            return
        self._recvs.pop(transfer_id, None)
        self._send_file_ack(transfer_id, "complete", next=state.total_parts)
        self.recv_done.emit(
            {
                "transfer_id": transfer_id,
                "name": state.final_path.name if state.final_path else state.name,
                "size": state.size,
                "path": str(state.final_path) if state.final_path else "",
                "sha256": digest,
            }
        )
        log.info("file received %s", state.final_path)

    def _abort_recv(self, transfer_id: str, message: str) -> None:
        state = self._recvs.pop(transfer_id, None)
        if state is None:
            return
        try:
            if state.file_handle:
                state.file_handle.close()
            if state.temp_path and state.temp_path.exists():
                state.temp_path.unlink()
        except OSError:
            pass
        self._send_file_ack(transfer_id, "error", error=message)
        self.recv_error.emit(
            {"transfer_id": transfer_id, "name": state.name, "error": message}
        )
        log.warning("receive failed %s: %s", state.name, message)

    def _on_cancel(self, payload: dict[str, Any]) -> None:
        transfer_id = str(payload.get("transfer_id", ""))
        state = self._recvs.pop(transfer_id, None)
        if state is not None:
            try:
                if state.file_handle:
                    state.file_handle.close()
                if state.temp_path and state.temp_path.exists():
                    state.temp_path.unlink()
            except OSError:
                pass
            self.recv_error.emit(
                {"transfer_id": transfer_id, "name": state.name, "error": "对端已取消"}
            )
        sender = self._sends.pop(transfer_id, None)
        if sender is not None:
            sender.canceled = True
            self.send_error.emit(
                {"transfer_id": transfer_id, "name": sender.name, "error": "对端已取消"}
            )

    def cancel_recv(self, transfer_id: str) -> None:
        state = self._recvs.get(transfer_id)
        if state is None:
            return
        self._send_file_ack(transfer_id, "error", error="接收方取消")
        self._send_frame(APP_FILE_CANCEL, {"transfer_id": transfer_id}, b"", 0, False, 0, 1)
        self._abort_recv(transfer_id, "已取消")

    def _send_accept(self, state: RecvState) -> None:
        """Send accept three times, spaced out.

        The first accept is sent immediately; if the radio/queue drops it the
        sender repeats BEGIN and we answer again.  Two extra copies make a
        single lost response much less likely on a busy ESP-NOW link.
        """
        self._send_file_ack(state.transfer_id, "accept", reliable=True, next=state.expected)

        def again(tid: str = state.transfer_id) -> None:
            current = self._recvs.get(tid)
            if current is not None:
                self._send_file_ack(tid, "accept", reliable=True, next=current.expected)

        QTimer.singleShot(140, again)
        QTimer.singleShot(420, again)

    def _send_file_ack(self, transfer_id: str, status: str, reliable: bool = False, **extra: Any) -> None:
        payload = {"transfer_id": transfer_id, "status": status}
        payload.update(extra)
        if status in {"accept", "complete", "error"}:
            log.info("file ack tx %s status=%s", transfer_id, status)
        self._send_frame(APP_FILE_ACK, payload, b"", 0, reliable, 0, 1)

    def _emit_recv(self, state: RecvState) -> None:
        pct = 100.0 if state.size == 0 else state.received * 100.0 / state.size
        eta = (state.size - state.received) / state.speed if state.speed > 1 else 0.0
        self.recv_progress.emit(
            {
                "transfer_id": state.transfer_id,
                "name": state.name,
                "size": state.size,
                "done": state.received,
                "percent": min(100.0, pct),
                "speed": max(0.0, state.speed),
                "eta": eta,
                "phase": "receiving",
            }
        )

    def tick(self) -> None:
        for state in list(self._sends.values()):
            self._pump_send(state)

    def shutdown(self) -> None:
        for transfer_id in list(self._sends):
            send = self._sends.pop(transfer_id, None)
            if send:
                send.canceled = True
        for transfer_id in list(self._recvs):
            self._abort_recv(transfer_id, "应用退出")
