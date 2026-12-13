"""Tests for multimodal payloads and OpenAI-compatible model discovery."""

from __future__ import annotations

import base64
import json
import sys
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from warmlink.core.llm import attach_image_to_messages, model_names  # noqa: E402


class _ModelHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path.rstrip("/") != "/v1/models":
            self.send_error(404)
            return
        body = json.dumps(
            {"object": "list", "data": [{"id": "qwen2.5-vl-7b"}, {"id": "llava:latest"}]}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        return


class VisionPayloadTests(unittest.TestCase):
    def test_attach_image_builds_openai_content_parts(self) -> None:
        raw = b"\x89PNG\r\n\x1a\nwarmlink-image"
        tmp_root = ROOT / ".tmp"
        tmp_root.mkdir(exist_ok=True)
        path = tmp_root / f"vision-{uuid.uuid4().hex}.png"
        path.write_bytes(raw)
        try:
            messages = [
                {"role": "system", "content": "be helpful"},
                {"role": "user", "content": "what is this?"},
            ]
            result = attach_image_to_messages(messages, str(path))
        finally:
            path.unlink(missing_ok=True)

        self.assertEqual(result[0], messages[0])
        content = result[-1]["content"]
        self.assertIsInstance(content, list)
        text = [part for part in content if part.get("type") == "text"]
        images = [part for part in content if part.get("type") == "image_url"]
        self.assertEqual(text[0]["text"], "what is this?")
        self.assertEqual(len(images), 1)
        url = images[0]["image_url"]["url"]
        self.assertTrue(url.startswith("data:image/png;base64,"))
        self.assertEqual(base64.b64decode(url.split(",", 1)[1]), raw)
        # The input list must not be mutated in place.
        self.assertIsInstance(messages[-1]["content"], str)

    def test_attach_image_without_user_message_appends_one(self) -> None:
        raw = b"\xff\xd8\xff\xe0jpeg"
        tmp_root = ROOT / ".tmp"
        tmp_root.mkdir(exist_ok=True)
        path = tmp_root / f"vision-{uuid.uuid4().hex}.jpg"
        path.write_bytes(raw)
        try:
            result = attach_image_to_messages([{"role": "system", "content": "s"}], str(path))
        finally:
            path.unlink(missing_ok=True)
        self.assertEqual(result[-1]["role"], "user")
        self.assertIn("image_url", [part["type"] for part in result[-1]["content"]])

    def test_model_list_parsing(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _ModelHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_address[1]}/v1"
            self.assertEqual(model_names(base), ["llava:latest", "qwen2.5-vl-7b"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
