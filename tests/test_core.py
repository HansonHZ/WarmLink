"""Core protocol / transfer tests for WarmLink (no serial hardware needed)."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
import unittest
import uuid
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QCoreApplication  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from warmlink.core.llm import LLMManager, _api_root, _extract_delta  # noqa: E402
from warmlink.core.protocol import (  # noqa: E402
    APP_CHAT,
    APP_FILE_ACK,
    APP_FILE_CHUNK,
    APP_HEADER_LEN,
    APP_MAGIC,
    APP_MAX_SIZE,
    FrameParser,
    HOST_DATA,
    HOST_MAGIC,
    HostFrame,
    build_app_frame,
    build_host_frame,
    crc16,
    crc16_ccitt,
    crc16_fast,
    json_bytes,
    parse_app_frame,
)
from warmlink.core.serial_link import SerialTransport  # noqa: E402
from warmlink.core.session import pack_llm_request  # noqa: E402
from warmlink.core.transfers import MAX_FILE_BYTES, TransferManager, safe_filename  # noqa: E402

APP = QCoreApplication.instance() or QCoreApplication([])


class ProtocolTests(unittest.TestCase):
    def test_crc_variants_are_identical(self) -> None:
        data = b"WarmLink \x00\xff\x10 protocol"
        self.assertEqual(crc16_ccitt(data), crc16_fast(data))
        self.assertEqual(crc16(data), crc16_fast(data))
        self.assertEqual(crc16(b"123456789"), 0x29B1)

    def test_host_frame_roundtrip_and_noise(self) -> None:
        frame = build_host_frame(HOST_DATA, b"hello \xe4\xbd\xa0\xe5\xa5\xbd", seq=42, flags=3)
        parser = FrameParser()
        parsed = parser.feed(b"\x00\x01noise" + frame[:4])
        self.assertEqual(parsed, [])
        parsed = parser.feed(frame[4:] + b"\x99")
        self.assertEqual(len(parsed), 1)
        item = parsed[0]
        self.assertIsInstance(item, HostFrame)
        self.assertEqual(item.type, HOST_DATA)
        self.assertEqual(item.seq, 42)
        self.assertEqual(item.flags, 3)
        self.assertEqual(item.payload, b"hello \xe4\xbd\xa0\xe5\xa5\xbd")

    def test_host_parser_recovers_from_bad_crc(self) -> None:
        good = build_host_frame(HOST_DATA, b"good", seq=7)
        bad = bytearray(build_host_frame(HOST_DATA, b"bad", seq=6))
        bad[-1] ^= 0xFF
        parser = FrameParser()
        parsed = parser.feed(bytes(bad) + good)
        self.assertEqual([f.payload for f in parsed], [b"good"])
        self.assertGreaterEqual(parser.bad_frames, 1)

    def test_app_frame_roundtrip_unicode(self) -> None:
        raw = build_app_frame(
            APP_CHAT,
            frame_id=0xDEADBEEF,
            json_data={"text": "你好，WarmLink", "nickname": "书房"},
            data=b"\x00\x01",
            part=2,
            parts=3,
            flags=1,
        )
        self.assertTrue(raw.startswith(APP_MAGIC))
        frame = parse_app_frame(raw)
        self.assertEqual(frame.kind, APP_CHAT)
        self.assertEqual(frame.frame_id, 0xDEADBEEF)
        self.assertEqual(frame.part, 2)
        self.assertEqual(frame.parts, 3)
        self.assertEqual(frame.json["text"], "你好，WarmLink")
        self.assertEqual(frame.data, b"\x00\x01")


class TransferTests(unittest.TestCase):
    def setUp(self) -> None:
        base = ROOT / ".tmp" / "tests"
        base.mkdir(parents=True, exist_ok=True)
        # tempfile.mkdtemp() creates a 0700 directory that the Windows
        # workspace sandbox refuses to write into; use a normal mkdir.
        self.root = base / ("core-" + uuid.uuid4().hex[:10])
        self.root.mkdir()
        self.sent = self.root / "sent.bin"
        self.payload = bytes((i * 17) & 0xFF for i in range(5000))
        self.sent.write_bytes(self.payload)
        self.send_events: list[dict] = []
        self.recv_events: list[dict] = []
        self.errors: list[dict] = []

    def tearDown(self) -> None:
        import shutil

        shutil.rmtree(self.root, ignore_errors=True)

    def test_small_file_roundtrip_sha256(self) -> None:
        outbox = self.root / "outbox"
        outbox.mkdir()

        # b is the receiver; a is the sender.  Frames are routed synchronously
        # so the test needs no real serial port or ESP-NOW radio.
        b: TransferManager
        a: TransferManager

        def a_send(kind, json_data, data, flags, reliable, part, parts):
            b.handle_frame(kind, 1, part, parts, json_data, data)

        def b_send(kind, json_data, data, flags, reliable, part, parts):
            a.handle_frame(kind, 1, part, parts, json_data, data)

        a = TransferManager(a_send, self.root / "a-recv")
        b = TransferManager(b_send, outbox)
        b.recv_done.connect(self.recv_events.append)
        a.send_done.connect(self.send_events.append)
        a.send_error.connect(self.errors.append)
        b.recv_error.connect(self.errors.append)

        transfer_id = a.start_send(self.sent)
        self.assertIsNotNone(transfer_id)
        deadline = time.monotonic() + 10
        while not self.recv_events and time.monotonic() < deadline:
            APP.processEvents()
            a.tick()
            time.sleep(0.005)

        self.assertFalse(self.errors, self.errors)
        self.assertTrue(self.recv_events, "receiver did not finish")
        self.assertTrue(self.send_events, "sender did not finish")
        saved = Path(self.recv_events[0]["path"])
        self.assertTrue(saved.exists())
        self.assertEqual(saved.read_bytes(), self.payload)
        self.assertEqual(self.recv_events[0]["sha256"], hashlib.sha256(self.payload).hexdigest())

    def test_filename_sanitising(self) -> None:
        self.assertEqual(safe_filename("../../evil.txt"), "evil.txt")
        self.assertEqual(safe_filename("a:b?.zip"), "a_b_.zip")
        self.assertEqual(safe_filename(""), "received.bin")

    def test_duplicate_begin_is_acked_again(self) -> None:
        frames: list[tuple] = []
        manager = TransferManager(lambda *args: frames.append(args), self.root / "recv")
        payload = {
            "transfer_id": "duplicate-begin",
            "name": "demo.bin",
            "size": 512,
            "sha256": "0" * 64,
            "parts": 1,
        }
        manager._on_begin(payload)
        manager._on_begin(payload)
        acks = [frame for frame in frames if frame[0] == APP_FILE_ACK]
        self.assertEqual(len(acks), 2)
        self.assertEqual(acks[0][1]["status"], "accept")
        self.assertEqual(acks[1][1]["status"], "accept")
        state = manager._recvs.pop("duplicate-begin")
        if state.file_handle:
            state.file_handle.close()
        if state.temp_path and state.temp_path.exists():
            state.temp_path.unlink()

    def test_accept_starts_first_chunk_without_timer(self) -> None:
        """A received accept must kick the sender immediately.

        Regression: accept used to update state and wait for the 25 ms
        session ticker.  On a busy UI thread the ticker could be delayed,
        leaving both sides waiting until timeout.
        """
        frames: list[int] = []
        manager = TransferManager(lambda kind, *a, **k: frames.append(kind), self.root / "recv")
        transfer_id = manager.start_send(self.sent)
        self.assertIsNotNone(transfer_id)
        state = manager._sends[transfer_id]
        deadline = time.monotonic() + 5
        while not state.sha256 and time.monotonic() < deadline:
            APP.processEvents()
            time.sleep(0.005)
        manager._on_file_ack({"transfer_id": transfer_id, "status": "accept", "next": 0})
        try:
            self.assertIn(APP_FILE_CHUNK, frames)
            self.assertTrue(state.accepted)
        finally:
            manager.cancel_send(transfer_id)

    def test_oversize_file_is_rejected(self) -> None:
        manager = TransferManager(lambda *a, **k: None, self.root / "recv")
        errors: list[dict] = []
        manager.send_error.connect(errors.append)
        with (
            patch.object(Path, "is_file", return_value=True),
            patch.object(
                Path,
                "stat",
                return_value=SimpleNamespace(st_size=MAX_FILE_BYTES + 1),
            ),
        ):
            transfer_id = manager.start_send(self.sent)
        self.assertIsNone(transfer_id)
        self.assertEqual(len(errors), 1)
        self.assertIn("上限", errors[0]["error"])


class SerialWriterTests(unittest.TestCase):
    class _FakeSerial:
        def __init__(self) -> None:
            self.is_open = True
            self.writes: list[bytes] = []

        def write(self, data: bytes) -> int:
            self.writes.append(bytes(data))
            return len(data)

        def close(self) -> None:
            self.is_open = False

    def test_writer_drains_queue_without_the_qt_thread(self) -> None:
        transport = SerialTransport()
        fake = self._FakeSerial()
        transport._serial = fake
        transport._start_writer()
        try:
            transport.send_frame(b"first")
            deadline = time.monotonic() + 2
            while not fake.writes and time.monotonic() < deadline:
                time.sleep(0.01)
            transport.send_frame(b"priority", high_priority=True)
            while len(fake.writes) < 2 and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(fake.writes, [b"first", b"priority"])
        finally:
            transport._stop_writer()
            transport._serial = None


class LLMTests(unittest.TestCase):
    def test_server_owns_max_tokens_and_timeout(self) -> None:
        manager = LLMManager()
        manager.configure(
            {
                "base_url": "http://127.0.0.1:1234/v1",
                "model": "qwen2.5-7b-instruct",
                "max_tokens": 8192,
                "timeout_sec": 120,
            }
        )
        self.assertEqual(manager.info()["max_tokens"], 8192)
        self.assertEqual(manager.info()["timeout_sec"], 120)

        class _Response:
            status_code = 200
            headers = {"Content-Type": "application/json"}

            def json(self):
                return {"choices": [{"message": {"content": "ok"}}]}

        with patch("warmlink.core.llm.requests.post", return_value=_Response()) as post:
            manager._run_request(
                "req-1",
                {
                    "model": "qwen2.5-7b-instruct",
                    "messages": [{"role": "user", "content": "hi"}],
                    "max_tokens": 1024,
                },
                threading.Event(),
            )
        body = post.call_args.kwargs["json"]
        self.assertEqual(body["max_tokens"], 8192)
        self.assertEqual(post.call_args.kwargs["timeout"], (6, 120))

    def test_pack_llm_request_fits_app_frame_and_keeps_latest_turn(self) -> None:
        messages = [{"role": "system", "content": "你是 WarmLink 无线大模型助手。"}]
        for index in range(12):
            messages.append({"role": "user", "content": f"第 {index} 轮：" + "很长的上下文内容" * 20})
            messages.append({"role": "assistant", "content": "收到。" * 30})
        messages.append({"role": "user", "content": "最后的问题：请总结上面的内容。"})
        body = {
            "request_id": "abc",
            "model": "qwen2.5-7b-instruct",
            "messages": messages,
            "max_tokens": 4096,
        }
        meta, packed = pack_llm_request(body)
        self.assertEqual(meta["encoding"], "zlib")
        self.assertLessEqual(len(packed) + APP_HEADER_LEN + len(json_bytes(meta)), APP_MAX_SIZE)
        decoded = json.loads(zlib.decompress(packed).decode("utf-8"))
        self.assertEqual(decoded["messages"][0]["role"], "system")
        self.assertEqual(decoded["messages"][-1]["content"], "最后的问题：请总结上面的内容。")

    def test_openai_and_ollama_deltas(self) -> None:
        self.assertEqual(_extract_delta({"choices": [{"delta": {"content": "你好"}}]}), "你好")
        self.assertEqual(_extract_delta({"choices": [{"message": {"content": "hi"}}]}), "hi")
        self.assertEqual(_extract_delta({"response": "ollama"}), "ollama")
        self.assertEqual(_extract_delta({"message": {"content": "local"}}), "local")
        self.assertEqual(_extract_delta({"choices": []}), "")

    def test_api_root(self) -> None:
        self.assertEqual(_api_root("http://127.0.0.1:1234/v1"), "http://127.0.0.1:1234/v1")
        self.assertEqual(_api_root("http://127.0.0.1:1234"), "http://127.0.0.1:1234/v1")
        self.assertEqual(
            _api_root("http://127.0.0.1:1234/v1/chat/completions"),
            "http://127.0.0.1:1234/v1",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
