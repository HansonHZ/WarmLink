from __future__ import annotations

import json
import logging
import secrets
import time
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from .config import Config
from .llm import LLMManager
from .protocol import (
    APP_ACK,
    APP_CHAT,
    APP_FILE_ACK,
    APP_FILE_BEGIN,
    APP_FILE_CANCEL,
    APP_FILE_CHUNK,
    APP_FILE_END,
    APP_HEADER_LEN,
    APP_LLM_CANCEL,
    APP_LLM_DELTA,
    APP_LLM_DONE,
    APP_LLM_ERROR,
    APP_LLM_MODELS,
    APP_LLM_MODELS_ACK,
    APP_LLM_REQ,
    APP_LLM_START,
    APP_MAX_SIZE,
    APP_NOTICE,
    APP_PING,
    APP_PONG,
    APP_PRESENCE,
    APP_TERM,
    AppFrameError,
    FLAG_ACK,
    HOST_CONFIG,
    HOST_CONFIG_ACK,
    HOST_CONTROL,
    HOST_CONTROL_ACK,
    HOST_DATA,
    HOST_ERROR,
    HOST_EVENT,
    HOST_HELLO,
    HOST_HELLO_ACK,
    HOST_PEER_DATA,
    HOST_PING,
    HOST_PONG,
    build_app_frame,
    build_host_frame,
    json_bytes,
    parse_app_frame,
)
from .config import APP_VERSION
from .serial_link import SerialTransport
from .transfers import TransferManager, human_size, safe_filename

log = logging.getLogger(__name__)


@dataclass
class PendingMessage:
    frame_id: int
    host_frame: bytes
    label: str
    attempts: int = 0
    next_try: float = 0.0
    created: float = 0.0


def pack_llm_request(body: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
    """Compress an LLM request into one app frame and trim old history if needed.

    ESP-NOW app frames are capped at 1024 bytes by the current firmware, so
    the chat history cannot be sent as raw JSON once a conversation grows.
    zlib usually keeps several turns under the cap without a firmware update.
    """
    current = dict(body)
    messages = [
        dict(message)
        for message in (body.get("messages") or [])
        if isinstance(message, dict)
    ]
    current["messages"] = messages
    limit = APP_MAX_SIZE - APP_HEADER_LEN - 40
    trimmed = False
    while True:
        packed = zlib.compress(json_bytes(current), 6)
        if len(packed) <= limit:
            meta = {"encoding": "zlib"}
            if trimmed:
                meta["trimmed"] = True
            return meta, packed
        if len(messages) > 1:
            first = messages[0].get("role") == "system"
            drop = 1 if first else 0
            if drop < len(messages) - 1:
                messages.pop(drop)
                trimmed = True
                continue
        if messages:
            content = messages[-1].get("content")
            if isinstance(content, str) and len(content) > 120:
                messages[-1]["content"] = content[: max(80, len(content) * 2 // 3)] + "…"
                trimmed = True
                continue
        raise ValueError("大模型请求过长，请清空对话或缩短提示词")


class SessionController(QObject):
    # transport / handshake
    state_changed = pyqtSignal(str, str)          # state, human detail
    device_info = pyqtSignal(object)
    link_status = pyqtSignal(object)
    stats_changed = pyqtSignal(object)
    ready_changed = pyqtSignal(bool)
    activity = pyqtSignal(str, str)                # message, level

    # application
    chat_received = pyqtSignal(object)
    chat_delivered = pyqtSignal(int, bool, str)
    terminal_received = pyqtSignal(object)
    presence_changed = pyqtSignal(object)
    peer_ack = pyqtSignal(int)
    peer_notice = pyqtSignal(object)

    file_send_started = pyqtSignal(object)
    file_send_progress = pyqtSignal(object)
    file_send_done = pyqtSignal(object)
    file_send_error = pyqtSignal(object)
    file_recv_offer = pyqtSignal(object)
    file_recv_progress = pyqtSignal(object)
    file_recv_done = pyqtSignal(object)
    file_recv_error = pyqtSignal(object)

    llm_started = pyqtSignal(str)
    llm_delta = pyqtSignal(str, str, int)
    llm_done = pyqtSignal(str, object)
    llm_error = pyqtSignal(str, str)
    llm_models = pyqtSignal(str, object)
    llm_model_info = pyqtSignal(object)
    llm_server_activity = pyqtSignal(str, str)

    def __init__(self, config: Config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.transport = SerialTransport(self)
        self.transfer = TransferManager(self._send_app, config.get("receive_dir"), self)
        self.llm = LLMManager(self)
        self.llm.configure(config.llm())

        self.ready = False
        self.device: dict[str, Any] = {}
        self.peer: dict[str, Any] = {}
        self.status: dict[str, Any] = {}
        self._next_id = secrets.randbelow(0x7FFFFFFF) + 1
        self._host_seq = 0
        self._pending: dict[int, PendingMessage] = {}
        self._seen: OrderedDict[tuple[int, int], float] = OrderedDict()
        self._last_board_rx = 0.0
        self._last_pong = 0.0
        self._last_hello = 0.0
        self._last_status = ""
        self._config_sent = False
        self._latency_ms = 0.0
        self._mode = "uart"

        self._handshake_timer = QTimer(self)
        self._handshake_timer.setInterval(500)
        self._handshake_timer.timeout.connect(self._handshake_tick)

        self._house_timer = QTimer(self)
        self._house_timer.setInterval(100)
        self._house_timer.timeout.connect(self._housekeeping)
        self._house_timer.start()

        self._presence_timer = QTimer(self)
        self._presence_timer.setInterval(9000)
        self._presence_timer.timeout.connect(self._announce_presence)

        self._file_timer = QTimer(self)
        self._file_timer.setInterval(25)
        self._file_timer.timeout.connect(self.transfer.tick)
        self._file_timer.start()

        self.transport.frames_received.connect(self._on_host_frames)
        self.transport.state_changed.connect(self._on_transport_state)
        self.transport.error.connect(self._on_transport_error)
        self.transport.stats_changed.connect(self._on_stats)

        self.transfer.send_started.connect(self.file_send_started)
        self.transfer.send_progress.connect(self.file_send_progress)
        self.transfer.send_done.connect(self.file_send_done)
        self.transfer.send_error.connect(self.file_send_error)
        self.transfer.recv_offer.connect(self.file_recv_offer)
        self.transfer.recv_progress.connect(self.file_recv_progress)
        self.transfer.recv_done.connect(self.file_recv_done)
        self.transfer.recv_error.connect(self.file_recv_error)

        self.llm.started.connect(self._on_llm_started)
        self.llm.delta.connect(self._on_llm_delta)
        self.llm.done.connect(self._on_llm_done)
        self.llm.error.connect(self._on_llm_error)
        self.llm.models_ready.connect(self._on_llm_models_ready)
        self.llm.models_error.connect(self._on_llm_models_error)
        self.llm.models_ack.connect(self._on_models_ack)
        self.llm.models_ack_error.connect(self._on_models_ack_error)
        self.llm.request_seen.connect(self._on_llm_request_seen)
        self.llm.info_changed.connect(self._on_llm_info_changed)

    # --------------------------------------------------------------- lifecycle
    @property
    def port(self) -> str:
        return self.transport.port

    @property
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str) -> None:
        self._mode = "usb" if mode == "usb" else "uart"

    def connect_port(self, port: str, baud: int | None = None) -> None:
        baud = int(baud or self.config.get("baud", 921600))
        self.config.set("port", port, save=False)
        self.config.set("baud", baud)
        self.ready = False
        self.device.clear()
        self.status.clear()
        self.peer.clear()
        self._last_board_rx = 0.0
        self._config_sent = False
        if self.transport.open(port, baud):
            self._handshake_timer.start()
            self._last_hello = 0.0
            self._send_hello()

    def disconnect(self) -> None:
        self._handshake_timer.stop()
        self._presence_timer.stop()
        self.ready = False
        self.ready_changed.emit(False)
        self.transport.close()
        self._pending.clear()

    def shutdown(self) -> None:
        self._handshake_timer.stop()
        self._presence_timer.stop()
        self._file_timer.stop()
        self.transfer.shutdown()
        self.llm.cancel_all()
        self.transport.close()

    def _on_transport_state(self, state: str, detail: str) -> None:
        if state == "open":
            self.state_changed.emit("waiting", "端口已打开，正在寻找 ESP32-S3 …")
        elif state == "error":
            self.ready = False
            self.ready_changed.emit(False)
            self.state_changed.emit("error", detail)
        elif state == "closed":
            self.ready = False
            self.ready_changed.emit(False)
            self.state_changed.emit("closed", detail)

    def _on_transport_error(self, message: str) -> None:
        self.activity.emit(message, "error")

    # --------------------------------------------------------------- handshake
    def _send_hello(self) -> None:
        if not self.transport.is_open:
            return
        payload = {
            "app": "WarmLink",
            "app_version": APP_VERSION,
            "proto": 1,
            "nickname": self._nickname(),
            "pair_code": str(self.config.get("pair_code", "WARM-LINK")),
            "channel": int(self.config.get("channel", 6)),
            "mode": self._mode,
        }
        self._send_host(HOST_HELLO, payload)
        self._last_hello = time.monotonic()

    def _handshake_tick(self) -> None:
        now = time.monotonic()
        if not self.transport.is_open:
            return
        if not self.ready:
            if now - self._last_hello >= 0.9:
                self._send_hello()
            if self._last_board_rx and now - self._last_board_rx > 4.0 and self._last_status != "waiting":
                self._last_status = "waiting"
                self.state_changed.emit("waiting", "已打开端口，等待固件响应（请检查固件/波特率）")
            return
        # Keep a heartbeat; absence of replies means the board reset or was unplugged.
        if now - self._last_pong > 3.0:
            self._send_host(HOST_PING, {"t": int(now * 1000)})
        if now - self._last_board_rx > 8.0:
            log.warning("board heartbeat lost")
            self.ready = False
            self.ready_changed.emit(False)
            self._last_status = "waiting"
            self.state_changed.emit("waiting", "ESP32-S3 无响应，正在重连 …")
            self._send_hello()

    def _on_hello_ack(self, payload: dict[str, Any]) -> None:
        self.device = payload
        self._last_board_rx = time.monotonic()
        self._last_pong = time.monotonic()
        if not self.ready:
            self.ready = True
            self.ready_changed.emit(True)
            self.state_changed.emit("ready", "ESP32-S3 链路已就绪")
            self._presence_timer.start()
            log.info("device ready: %s", payload)
        self.device_info.emit(payload)
        # Push the pairing configuration only once per connection/handshake.
        if not self._config_sent:
            self._config_sent = True
            self._send_config()
        self._send_host(HOST_PING, {"t": int(time.time() * 1000)})
        self._announce_presence()

    def _send_config(self) -> None:
        self._send_host(
            HOST_CONFIG,
            {
                "pair_code": str(self.config.get("pair_code", "WARM-LINK")),
                "channel": int(self.config.get("channel", 6)),
                "nickname": self._nickname(),
            },
        )

    def apply_pairing(self, pair_code: str, channel: int) -> None:
        self.config.set("pair_code", pair_code)
        self.config.set("channel", int(channel))
        if self.ready:
            self._send_config()
            self.activity.emit("配对参数已发送，正在重新配对 …", "info")

    def clear_pairing(self) -> None:
        if not self.ready:
            self.activity.emit("串口未就绪，无法清除配对", "warning")
            return
        self._send_host(HOST_CONTROL, {"cmd": "pair_clear", "confirm": True})
        self.status["paired"] = False
        self.status["online"] = False
        self.status["peer"] = ""
        self.link_status.emit(dict(self.status))
        self.activity.emit("已请求 ESP32-S3 清除配对 …", "info")

    def request_status(self) -> None:
        if self.ready:
            self._send_host(HOST_CONTROL, {"cmd": "status"})

    # ------------------------------------------------------------- host frames
    def _send_host(self, frame_type: int, payload: dict[str, Any] | None = None, *, high: bool = False) -> None:
        if not self.transport.is_open:
            return
        raw = b""
        if payload is not None:
            raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._host_seq = (self._host_seq + 1) & 0xFFFF
        self.transport.send_frame(
            build_host_frame(frame_type, raw, seq=self._host_seq), high_priority=high
        )

    def _on_host_frames(self, frames: list) -> None:
        for frame in frames:
            self._last_board_rx = time.monotonic()
            try:
                self._dispatch_host_frame(frame)
            except Exception:  # noqa: BLE001 - a malformed frame must not kill the app
                log.exception("failed to handle host frame 0x%02x", frame.type)
                self.activity.emit("收到无法解析的链路数据", "warning")

    def _dispatch_host_frame(self, frame: Any) -> None:
        if frame.type == HOST_HELLO_ACK:
            self._on_hello_ack(frame.json())
        elif frame.type == HOST_CONFIG_ACK:
            info = frame.json()
            self._config_sent = True
            self.status.update(info)
            self.link_status.emit(dict(self.status))
        elif frame.type == HOST_EVENT:
            self._on_event(frame.json())
        elif frame.type == HOST_PONG:
            self._last_pong = time.monotonic()
            info = frame.json()
            sent = int(info.get("t", 0) or 0)
            if sent:
                self._latency_ms = max(0.0, time.time() * 1000 - sent)
            self.status["latency_ms"] = self._latency_ms
            if not self.ready:
                self.ready = True
                self.ready_changed.emit(True)
                self.state_changed.emit("ready", "ESP32-S3 链路已就绪")
        elif frame.type in (HOST_DATA, HOST_PEER_DATA):
            self._on_peer_payload(frame.payload)
        elif frame.type == HOST_ERROR:
            info = frame.json()
            message = str(info.get("message") or info.get("error") or "固件报告错误")
            self.activity.emit(message, "error")
        elif frame.type == HOST_CONTROL_ACK:
            info = frame.json()
            self.status.update(info)
            self.link_status.emit(dict(self.status))
            if info.get("cmd") == "pair_clear":
                self.activity.emit("配对已清除，两块板正在重新寻找对方", "info")
        elif frame.type == HOST_PING:
            self._send_host(HOST_PONG, {"t": frame.json().get("t", 0)}, high=True)

    def _on_event(self, info: dict[str, Any]) -> None:
        if info.get("type") == "error":
            message = str(info.get("message") or "链路错误")
            self.activity.emit(message, "error")
            return
        if info.get("type") in {"status", "link"}:
            self.status.update(info)
            if "peer" in info:
                self.peer["id"] = info.get("peer", "")
            self.link_status.emit(dict(self.status))
            if info.get("paired") and not info.get("online", True):
                self.state_changed.emit("paired_offline", "已配对，但暂时收不到对端信号")
            elif info.get("paired") and info.get("online", False):
                self.state_changed.emit("ready", "无线链路正常")
            elif info.get("paired") is False:
                self.state_changed.emit("unpaired", "等待两块 ESP32-S3 配对 …")

    def _on_stats(self, stats: dict[str, Any]) -> None:
        merged = dict(stats)
        merged["latency_ms"] = self._latency_ms
        merged["queued"] = self.transport.queued_frames
        self.stats_changed.emit(merged)

    # -------------------------------------------------------------- app frames
    def _alloc_id(self) -> int:
        self._next_id = (self._next_id + 1) & 0xFFFFFFFF
        if self._next_id == 0:
            self._next_id = 1
        return self._next_id

    def _send_app(
        self,
        kind: int,
        json_data: dict[str, Any] | None = None,
        data: bytes = b"",
        flags: int = 0,
        reliable: bool = False,
        part: int = 0,
        parts: int = 1,
        *,
        label: str = "",
    ) -> int:
        frame_id = self._alloc_id()
        try:
            payload = build_app_frame(
                kind,
                frame_id=frame_id,
                json_data=json_data or {},
                data=data,
                part=part,
                parts=parts,
                flags=flags | (FLAG_ACK if reliable else 0),
            )
        except ValueError as exc:
            log.warning("app frame rejected: %s", exc)
            self.activity.emit(f"{label or '消息'}过长，未发送：{exc}", "warning")
            if kind == APP_CHAT:
                self.chat_delivered.emit(frame_id, False, str(exc))
            elif kind == APP_LLM_REQ:
                # The UI must not sit forever on a request that never left the host.
                raise
            return frame_id
        self._host_seq = (self._host_seq + 1) & 0xFFFF
        host_frame = build_host_frame(HOST_DATA, payload, seq=self._host_seq)
        if not self.ready:
            self.activity.emit("链路未就绪，消息未发送", "warning")
            self.chat_delivered.emit(frame_id, False, "链路未就绪")
            return frame_id
        self.transport.send_frame(host_frame, high_priority=kind in (APP_ACK, APP_PONG))
        if kind not in (APP_FILE_CHUNK, APP_ACK, APP_PONG, APP_TERM):
            log.info(
                "app tx kind=0x%02x id=%08x bytes=%d reliable=%s",
                kind,
                frame_id,
                len(payload),
                reliable,
            )
        if reliable:
            now = time.monotonic()
            self._pending[frame_id] = PendingMessage(
                frame_id=frame_id,
                host_frame=host_frame,
                label=label or f"0x{kind:02x}",
                next_try=now + 0.8,
                created=now,
            )
        return frame_id

    def _on_peer_payload(self, payload: bytes) -> None:
        try:
            frame = parse_app_frame(payload)
        except AppFrameError as exc:
            log.warning("bad app frame: %s", exc)
            return
        key = (frame.frame_id, frame.kind)
        now = time.monotonic()
        duplicate = key in self._seen
        self._seen[key] = now
        self._seen.move_to_end(key)
        while len(self._seen) > 512:
            self._seen.popitem(last=False)
        if duplicate:
            if frame.flags & FLAG_ACK and frame.kind != APP_ACK:
                self._send_ack(frame.frame_id)
            return
        try:
            self._dispatch_app(frame)
        finally:
            if frame.flags & FLAG_ACK and frame.kind != APP_ACK:
                self._send_ack(frame.frame_id)

    def _send_ack(self, frame_id: int) -> None:
        payload = build_app_frame(APP_ACK, frame_id=self._alloc_id(), json_data={"ack_id": frame_id})
        self._host_seq = (self._host_seq + 1) & 0xFFFF
        self.transport.send_frame(build_host_frame(HOST_DATA, payload, seq=self._host_seq), high_priority=True)

    def _dispatch_app(self, frame: Any) -> None:
        kind = frame.kind
        info = frame.json
        if kind not in (APP_FILE_CHUNK, APP_ACK, APP_PONG, APP_TERM):
            log.info(
                "app rx kind=0x%02x id=%08x bytes=%d",
                kind,
                int(frame.frame_id),
                len(frame.data),
            )
        if kind == APP_ACK:
            ack_id = int(info.get("ack_id", frame.frame_id) or 0)
            pending = self._pending.pop(ack_id, None)
            if pending is not None:
                self.peer_ack.emit(ack_id)
                self.chat_delivered.emit(ack_id, True, "")
            return
        if kind == APP_PRESENCE:
            self.peer.update(info)
            self.presence_changed.emit(dict(self.peer))
            return
        if kind == APP_CHAT:
            self.chat_received.emit(info)
            return
        if kind == APP_TERM:
            self.terminal_received.emit(frame.data)
            return
        if kind == APP_PING:
            self._send_app(APP_PONG, {"t": info.get("t", 0)}, reliable=False)
            return
        if kind == APP_PONG:
            return
        if kind in (APP_FILE_BEGIN, APP_FILE_CHUNK, APP_FILE_END, APP_FILE_ACK, APP_FILE_CANCEL):
            self.transfer.handle_frame(kind, frame.frame_id, frame.part, frame.parts, info, frame.data)
            return
        if kind == APP_LLM_REQ:
            if info.get("encoding") == "zlib":
                try:
                    decoded = json.loads(zlib.decompress(frame.data).decode("utf-8"))
                except (zlib.error, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    log.warning("bad compressed llm request: %s", exc)
                    self.llm_error.emit(str(info.get("request_id") or frame.frame_id), "大模型请求解压失败")
                    return
                if not isinstance(decoded, dict):
                    self.llm_error.emit(str(info.get("request_id") or frame.frame_id), "大模型请求格式错误")
                    return
                info = decoded
            request_id = str(info.get("request_id") or frame.frame_id)
            payload = dict(info)
            image_name = str(payload.get("image_name") or "")
            if image_name:
                path = self.transfer.receive_dir / safe_filename(image_name)
                if not path.is_file():
                    self.llm_error.emit(request_id, "图片尚未到达服务端，请重试")
                    return
                payload["image_path"] = str(path)
            self.llm.handle_request(request_id, payload)
            return
        if kind == APP_LLM_CANCEL:
            self.llm.cancel(str(info.get("request_id", "")))
            return
        if kind == APP_LLM_MODELS:
            self.llm.handle_models_request(str(info.get("request_id") or frame.frame_id))
            return
        if kind == APP_LLM_START:
            self.llm_started.emit(str(info.get("request_id", "")))
            return
        if kind == APP_LLM_DELTA:
            self.llm_delta.emit(
                str(info.get("request_id", "")),
                frame.data.decode("utf-8", errors="replace"),
                frame.part,
            )
            return
        if kind == APP_LLM_DONE:
            self.llm_done.emit(str(info.get("request_id", "")), info)
            return
        if kind == APP_LLM_ERROR:
            self.llm_error.emit(
                str(info.get("request_id", "")), str(info.get("message") or info.get("error") or "未知错误")
            )
            return
        if kind == APP_LLM_MODELS_ACK:
            self.llm_models.emit(str(info.get("request_id", "")), info.get("models", []))
            meta = {
                "model": str(info.get("model") or ""),
                "max_tokens": int(info.get("max_tokens") or 0),
                "timeout_sec": int(info.get("timeout_sec") or 0),
            }
            if meta["model"] or meta["max_tokens"]:
                self.llm_model_info.emit(meta)
            return
        if kind == APP_NOTICE:
            self.peer_notice.emit(info)
            return

    # --------------------------------------------------------------------- api
    def _nickname(self) -> str:
        name = str(self.config.get("nickname") or "").strip()
        if name:
            return name
        import getpass
        import platform

        return f"{platform.node() or getpass.getuser()}"

    def _announce_presence(self) -> None:
        if not self.ready:
            return
        self._send_app(
            APP_PRESENCE,
            {
                "nickname": self._nickname(),
                "mode": self._mode,
                "app_version": APP_VERSION,
                "llm_role": str(self.config.llm().get("role") or "server"),
                "llm_model": str(self.config.llm().get("model") or ""),
                "llm_max_tokens": int(self.config.llm().get("max_tokens") or 1024),
                "llm_timeout_sec": int(self.config.llm().get("timeout_sec") or 300),
                "ts": int(time.time()),
            },
            reliable=False,
        )

    def send_chat(self, text: str) -> int:
        return self._send_app(
            APP_CHAT,
            {
                "text": text,
                "nickname": self._nickname(),
                "ts": int(time.time() * 1000),
            },
            reliable=True,
            label="聊天消息",
        )

    def send_terminal(self, data: bytes, *, hex_mode: bool = False) -> int:
        return self._send_app(APP_TERM, {"hex": hex_mode}, data=data, reliable=False)

    def start_file(self, path: str | Path) -> str | None:
        return self.transfer.start_send(path)

    def request_models(self) -> int | None:
        request_id = self._alloc_id()
        self._send_app(
            APP_LLM_MODELS,
            {"request_id": f"{request_id:08x}"},
            reliable=True,
            label="获取模型列表",
        )
        return request_id

    def send_llm_request(self, payload: dict[str, Any]) -> str:
        request_id = f"{self._alloc_id():08x}"
        body = dict(payload)
        body["request_id"] = request_id
        meta, packed = pack_llm_request(body)
        log.info("LLM request %s packed into %d bytes", request_id, len(packed))
        self._send_app(
            APP_LLM_REQ,
            meta,
            data=packed,
            reliable=True,
            label="大模型请求",
        )
        return request_id

    def cancel_llm(self, request_id: str) -> None:
        self._send_app(APP_LLM_CANCEL, {"request_id": request_id}, reliable=False)
        self.llm.cancel(request_id)

    def test_llm_server(self) -> None:
        self.llm.fetch_models()

    def set_receive_dir(self, path: str) -> None:
        self.transfer.set_receive_dir(path)
        self.config.set("receive_dir", path)

    # ------------------------------------------------------------ LLM plumbing
    def _on_llm_started(self, request_id: str) -> None:
        self._send_app(APP_LLM_START, {"request_id": request_id}, reliable=False)
        self.llm_server_activity.emit("开始生成", request_id)

    def _on_llm_delta(self, request_id: str, text: str, part: int) -> None:
        self._send_app(
            APP_LLM_DELTA,
            {"request_id": request_id},
            data=text.encode("utf-8"),
            reliable=False,
            part=part,
            parts=0,
        )
        self.llm_delta.emit(request_id, text, part)

    def _on_llm_done(self, request_id: str, info: dict[str, Any]) -> None:
        body = {"request_id": request_id, "parts": info.get("parts", 0), "usage": info.get("usage", {})}
        self._send_app(APP_LLM_DONE, body, reliable=True, label="生成完成")
        self.llm_done.emit(request_id, info)
        self.llm_server_activity.emit("生成完成", request_id)

    def _on_llm_error(self, request_id: str, message: str) -> None:
        self._send_app(APP_LLM_ERROR, {"request_id": request_id, "message": message}, reliable=True)
        self.llm_error.emit(request_id, message)
        self.llm_server_activity.emit(f"生成失败：{message}", request_id)

    def _on_llm_models_ready(self, models: list[str]) -> None:
        # Local UI refresh (server role); remote model requests are answered below.
        self.llm_models.emit("local", models)

    def _on_llm_models_error(self, message: str) -> None:
        self.llm_server_activity.emit(message, "")
        self.llm_error.emit("models", message)

    def _on_models_ack(self, request_id: str, models: list[str]) -> None:
        body = {"request_id": request_id, "models": models[:100]}
        body.update(self.llm.info())
        self._send_app(APP_LLM_MODELS_ACK, body, reliable=True, label="模型列表")

    def _on_llm_info_changed(self, info: dict[str, Any]) -> None:
        # A client's local settings are not the service host's capabilities.
        if str(self.config.llm().get("role") or "server") == "server":
            self.llm_model_info.emit(dict(info))

    def announce_presence(self) -> None:
        """Re-announce after the local LLM configuration changes."""
        self._announce_presence()

    def _on_models_ack_error(self, request_id: str, message: str) -> None:
        self._send_app(
            APP_LLM_ERROR,
            {"request_id": request_id, "message": message},
            reliable=True,
        )

    def _on_llm_request_seen(self, payload: dict[str, Any]) -> None:
        model = payload.get("model", "")
        log.info("LLM request received: %s model=%s", payload.get("request_id", ""), model)
        self.llm_server_activity.emit(f"收到远端请求 · {model or '默认模型'}", str(payload.get("request_id", "")))

    # ------------------------------------------------------------- housekeeping
    def _housekeeping(self) -> None:
        now = time.monotonic()
        for frame_id, pending in list(self._pending.items()):
            if now < pending.next_try:
                continue
            pending.attempts += 1
            if pending.attempts > 6 or now - pending.created > 15:
                self._pending.pop(frame_id, None)
                self.chat_delivered.emit(frame_id, False, "对端没有确认，请检查无线配对")
                self.activity.emit(f"{pending.label}发送失败：对端无响应", "warning")
                continue
            pending.next_try = now + 0.9
            self.transport.send_frame(pending.host_frame)
        if not self.ready and self.transport.is_open:
            if now - self._last_board_rx > 6 and self._last_status != "waiting":
                self._last_status = "waiting"
                self.state_changed.emit("waiting", "设备无响应，请检查固件或端口")
