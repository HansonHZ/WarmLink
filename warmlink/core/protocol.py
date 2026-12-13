"""Wire protocols used by WarmLink.

Two layers live here:

1. Host frame  (PC <-> ESP32-S3, over UART0 or native USB-CDC)
2. App frame   (PC <-> PC, carried opaquely inside a host DATA frame)

Both are little endian.  The first layer is deliberately small and easy to
re-implement in Arduino C++; the second layer is JSON friendly and is where
chat / terminal / file / LLM semantics live.
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from typing import Any, Iterable


# ---------------------------------------------------------------------------
# Host <-> ESP32-S3 frames
# ---------------------------------------------------------------------------

HOST_MAGIC = b"\xA5\x5A"
HOST_VERSION = 1
HOST_HEADER_LEN = 9          # magic(2) ver type flags seq(2) len(2)
HOST_CRC_LEN = 2
HOST_MAX_PAYLOAD = 1024
HOST_MAX_FRAME = HOST_HEADER_LEN + HOST_MAX_PAYLOAD + HOST_CRC_LEN

# Frame types.  Keep these in sync with firmware/WarmLink/protocol.h.
HOST_HELLO = 0x01
HOST_HELLO_ACK = 0x02
HOST_CONFIG = 0x03
HOST_CONFIG_ACK = 0x04
HOST_DATA = 0x10             # PC -> peer PC
HOST_PEER_DATA = 0x11        # peer PC -> PC
HOST_CONTROL = 0x20          # pair_clear / reboot / ping
HOST_CONTROL_ACK = 0x21
HOST_PING = 0x30
HOST_PONG = 0x31
HOST_EVENT = 0x40            # JSON event from firmware
HOST_ERROR = 0x41            # JSON error from firmware


def crc16_ccitt(data: bytes, crc: int = 0xFFFF) -> int:
    """CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection)."""
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def _crc_table() -> tuple[int, ...]:
    table = []
    for value in range(256):
        crc = value << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
        table.append(crc)
    return tuple(table)


_CRC_TABLE = _crc_table()


def crc16_fast(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc = ((crc << 8) & 0xFFFF) ^ _CRC_TABLE[((crc >> 8) ^ byte) & 0xFF]
    return crc


# Compatibility aliases: crc16_fast is byte-for-byte identical to the firmware.
crc16 = crc16_fast


@dataclass(slots=True)
class HostFrame:
    type: int
    payload: bytes = b""
    flags: int = 0
    seq: int = 0

    def json(self) -> dict[str, Any]:
        if not self.payload:
            return {}
        try:
            value = json.loads(self.payload.decode("utf-8"))
            return value if isinstance(value, dict) else {"value": value}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {}


def build_host_frame(frame_type: int, payload: bytes = b"", *, seq: int = 0, flags: int = 0) -> bytes:
    payload = bytes(payload)
    if len(payload) > HOST_MAX_PAYLOAD:
        raise ValueError(f"host payload too large: {len(payload)} > {HOST_MAX_PAYLOAD}")
    head = struct.pack(
        "<2sBB B H H",
        HOST_MAGIC,
        HOST_VERSION,
        frame_type & 0xFF,
        flags & 0xFF,
        seq & 0xFFFF,
        len(payload),
    )
    body = head + payload
    return body + struct.pack("<H", crc16(body[2:]))


class FrameParser:
    """Incremental, noise-tolerant parser for HostFrame."""

    def __init__(self, *, max_buffer: int = 8192) -> None:
        self._buf = bytearray()
        self._max_buffer = max_buffer
        self.bad_frames = 0
        self.dropped_bytes = 0

    def reset(self) -> None:
        self._buf.clear()

    def feed(self, data: bytes) -> list[HostFrame]:
        if data:
            self._buf.extend(data)
        out: list[HostFrame] = []
        while True:
            start = self._buf.find(HOST_MAGIC)
            if start < 0:
                # Keep one byte in case it is the first half of the magic.
                if len(self._buf) > 1:
                    self.dropped_bytes += len(self._buf) - 1
                    del self._buf[:-1]
                return out
            if start:
                self.dropped_bytes += start
                del self._buf[:start]
            if len(self._buf) < HOST_HEADER_LEN:
                return out
            version = self._buf[2]
            length = struct.unpack_from("<H", self._buf, 7)[0]
            if version != HOST_VERSION or length > HOST_MAX_PAYLOAD:
                self.bad_frames += 1
                self.dropped_bytes += 1
                del self._buf[0]
                continue
            frame_len = HOST_HEADER_LEN + length + HOST_CRC_LEN
            if len(self._buf) < frame_len:
                return out
            raw = bytes(self._buf[:frame_len])
            expected = struct.unpack_from("<H", raw, HOST_HEADER_LEN + length)[0]
            if crc16(raw[2 : HOST_HEADER_LEN + length]) != expected:
                self.bad_frames += 1
                self.dropped_bytes += 1
                del self._buf[0]
                continue
            frame_type = raw[3]
            flags = raw[4]
            seq = struct.unpack_from("<H", raw, 5)[0]
            payload = raw[HOST_HEADER_LEN : HOST_HEADER_LEN + length]
            out.append(HostFrame(frame_type, payload, flags, seq))
            del self._buf[:frame_len]
        # Unreachable, but keeps static analysers happy.
        return out


# ---------------------------------------------------------------------------
# PC <-> PC application frames
# ---------------------------------------------------------------------------

APP_MAGIC = b"WL"
APP_VERSION = 1
APP_HEADER_LEN = 15  # magic(2) ver kind flags id(4) part(2) parts(2) json_len(2)
APP_MAX_SIZE = HOST_MAX_PAYLOAD

# Kinds
APP_CHAT = 1
APP_TERM = 2
APP_FILE_BEGIN = 3
APP_FILE_CHUNK = 4
APP_FILE_END = 5
APP_FILE_ACK = 6
APP_FILE_CANCEL = 7
APP_LLM_REQ = 8
APP_LLM_START = 9
APP_LLM_DELTA = 10
APP_LLM_DONE = 11
APP_LLM_ERROR = 12
APP_LLM_CANCEL = 13
APP_ACK = 14
APP_PING = 15
APP_PONG = 16
APP_PRESENCE = 17
APP_LLM_MODELS = 18
APP_LLM_MODELS_ACK = 19
APP_NOTICE = 20

# Flags
FLAG_ACK = 0x01
FLAG_HEX = 0x02
FLAG_FINAL = 0x04

APP_KIND_NAMES = {
    APP_CHAT: "chat",
    APP_TERM: "term",
    APP_FILE_BEGIN: "file_begin",
    APP_FILE_CHUNK: "file_chunk",
    APP_FILE_END: "file_end",
    APP_FILE_ACK: "file_ack",
    APP_FILE_CANCEL: "file_cancel",
    APP_LLM_REQ: "llm_req",
    APP_LLM_START: "llm_start",
    APP_LLM_DELTA: "llm_delta",
    APP_LLM_DONE: "llm_done",
    APP_LLM_ERROR: "llm_error",
    APP_LLM_CANCEL: "llm_cancel",
    APP_ACK: "ack",
    APP_PING: "ping",
    APP_PONG: "pong",
    APP_PRESENCE: "presence",
    APP_LLM_MODELS: "llm_models",
    APP_LLM_MODELS_ACK: "llm_models_ack",
    APP_NOTICE: "notice",
}


def json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


@dataclass(slots=True)
class AppFrame:
    kind: int
    frame_id: int
    part: int = 0
    parts: int = 1
    flags: int = 0
    json: dict[str, Any] = field(default_factory=dict)
    data: bytes = b""

    def encode(self) -> bytes:
        json_data = json_bytes(self.json) if self.json else b""
        total = APP_HEADER_LEN + len(json_data) + len(self.data)
        if total > APP_MAX_SIZE:
            raise ValueError(f"app frame too large: {total} > {APP_MAX_SIZE}")
        head = struct.pack(
            "<2sBB B I H H H",
            APP_MAGIC,
            APP_VERSION,
            self.kind & 0xFF,
            self.flags & 0xFF,
            self.frame_id & 0xFFFFFFFF,
            self.part & 0xFFFF,
            self.parts & 0xFFFF,
            len(json_data),
        )
        return head + json_data + self.data


class AppFrameError(ValueError):
    pass


def parse_app_frame(payload: bytes) -> AppFrame:
    if len(payload) < APP_HEADER_LEN:
        raise AppFrameError("short app frame")
    magic, version, kind, flags, frame_id, part, parts, json_len = struct.unpack_from("<2sBBBIHHH", payload, 0)
    if magic != APP_MAGIC or version != APP_VERSION:
        raise AppFrameError("bad app magic/version")
    if APP_HEADER_LEN + json_len > len(payload):
        raise AppFrameError("bad json length")
    raw_json = payload[APP_HEADER_LEN : APP_HEADER_LEN + json_len]
    data = payload[APP_HEADER_LEN + json_len :]
    parsed: dict[str, Any] = {}
    if raw_json:
        try:
            value = json.loads(raw_json.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AppFrameError(f"bad json: {exc}") from exc
        if not isinstance(value, dict):
            raise AppFrameError("json root must be an object")
        parsed = value
    return AppFrame(kind=kind, frame_id=frame_id, part=part, parts=parts, flags=flags, json=parsed, data=data)


def build_app_frame(
    kind: int,
    *,
    frame_id: int,
    json_data: dict[str, Any] | None = None,
    data: bytes = b"",
    part: int = 0,
    parts: int = 1,
    flags: int = 0,
) -> bytes:
    return AppFrame(
        kind=kind,
        frame_id=frame_id,
        part=part,
        parts=parts,
        flags=flags,
        json=json_data or {},
        data=bytes(data),
    ).encode()


def make_app_ack(frame_id: int, *, status: str = "ok") -> bytes:
    return build_app_frame(APP_ACK, frame_id=frame_id, json_data={"ack_id": frame_id, "status": status})


def chunked_parts(parts: int) -> Iterable[int]:
    return range(max(1, parts))
