from __future__ import annotations

import base64
import json
import logging
import mimetypes
import threading
import time
from pathlib import Path
from typing import Any
import requests
from PyQt5.QtCore import QObject, pyqtSignal

log = logging.getLogger(__name__)


def model_names(base_url: str, api_key: str = "", timeout: float = 6.0) -> list[str]:
    """Return the model ids exposed by an OpenAI-compatible server."""
    models_url, _ = api_urls(base_url)
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    response = requests.get(models_url, headers=headers, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    items = data.get("data", data if isinstance(data, list) else [])
    names: list[str] = []
    for item in items:
        if isinstance(item, dict):
            name = item.get("id") or item.get("name")
        else:
            name = str(item)
        if name:
            names.append(str(name))
    return sorted(set(names))


def attach_image_to_messages(messages: list[dict[str, Any]], image_path: str | Path) -> list[dict[str, Any]]:
    """Attach one local image to the last user message as an OpenAI data URL."""
    path = Path(image_path)
    raw = path.read_bytes()
    if not raw:
        raise ValueError("图片文件为空")
    if len(raw) > 12 * 1024 * 1024:
        raise ValueError("图片超过 12 MB，请压缩后再发送")
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    if not mime.startswith("image/"):
        mime = "image/jpeg"
    data_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"

    result: list[dict[str, Any]] = []
    attached = False
    for message in reversed(messages or []):
        if attached or not isinstance(message, dict) or message.get("role") != "user":
            result.append(message)
            continue
        copy = dict(message)
        content = copy.get("content")
        if isinstance(content, list):
            text = " ".join(
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        else:
            text = str(content or "")
        copy["content"] = [
            {"type": "text", "text": text or "请描述这张图片。"},
            {"type": "image_url", "image_url": {"url": data_url}},
        ]
        result.append(copy)
        attached = True
    result.reverse()
    if not attached:
        result.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请描述这张图片。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        )
    return result


def _api_root(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        base = "http://127.0.0.1:1234/v1"
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")].rstrip("/")
    if not base.endswith("/v1"):
        base += "/v1"
    return base


def api_urls(base_url: str) -> tuple[str, str]:
    root = _api_root(base_url)
    return root + "/models", root + "/chat/completions"


class LLMManager(QObject):
    """Small OpenAI-compatible client used by the PC that hosts the model.

    The remote PC only sends prompts through ESP-NOW; HTTP never leaves this
    machine.  All network calls happen on daemon threads and results are
    delivered back to the UI thread through Qt signals.
    """

    models_ready = pyqtSignal(object)
    models_error = pyqtSignal(str)
    models_ack = pyqtSignal(str, object)
    models_ack_error = pyqtSignal(str, str)
    info_changed = pyqtSignal(object)
    started = pyqtSignal(str)
    delta = pyqtSignal(str, str, int)
    done = pyqtSignal(str, object)
    error = pyqtSignal(str, str)
    request_seen = pyqtSignal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.base_url = "http://127.0.0.1:1234/v1"
        self.api_key = ""
        self.model = ""
        self.max_tokens = 1024
        self.timeout_sec = 300
        self._cancel: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def configure(self, settings: dict[str, Any]) -> None:
        self.base_url = str(settings.get("base_url") or self.base_url)
        self.api_key = str(settings.get("api_key") or "")
        self.model = str(settings.get("model") or "")
        try:
            self.max_tokens = max(0, int(settings.get("max_tokens") or 1024))
        except (TypeError, ValueError):
            self.max_tokens = 1024
        try:
            self.timeout_sec = min(1800, max(5, int(settings.get("timeout_sec") or 300)))
        except (TypeError, ValueError):
            self.timeout_sec = 300
        self.info_changed.emit(self.info())

    def info(self) -> dict[str, Any]:
        """Small, additive metadata sent to the remote client."""
        return {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "timeout_sec": self.timeout_sec,
        }

    def cancel(self, request_id: str) -> None:
        with self._lock:
            event = self._cancel.get(request_id)
        if event:
            event.set()

    def cancel_all(self) -> None:
        with self._lock:
            events = list(self._cancel.values())
        for event in events:
            event.set()

    def fetch_models(self) -> None:
        base = self.base_url
        key = self.api_key

        def work() -> None:
            try:
                models_url, _ = api_urls(base)
                headers = {"Authorization": f"Bearer {key}"} if key else {}
                response = requests.get(models_url, headers=headers, timeout=6)
                if response.status_code >= 400:
                    message = _short_error(response)
                    self.models_error.emit(f"服务端返回 HTTP {response.status_code}：{message}")
                    return
                data = response.json()
                items = data.get("data", data if isinstance(data, list) else [])
                models = []
                for item in items:
                    if isinstance(item, dict):
                        name = item.get("id") or item.get("name")
                    else:
                        name = str(item)
                    if name:
                        models.append(str(name))
                self.models_ready.emit(sorted(set(models)))
            except requests.RequestException as exc:
                self.models_error.emit(f"无法连接大模型服务：{exc}")
            except (ValueError, TypeError) as exc:
                self.models_error.emit(f"模型列表格式异常：{exc}")

        threading.Thread(target=work, name="warmlink-models", daemon=True).start()

    def handle_request(self, request_id: str, payload: dict[str, Any]) -> None:
        event = threading.Event()
        with self._lock:
            self._cancel[request_id] = event
        self.started.emit(request_id)
        self.request_seen.emit(payload)
        threading.Thread(
            target=self._run_request,
            args=(request_id, payload, event),
            name=f"warmlink-llm-{request_id[:6]}",
            daemon=True,
        ).start()

    def handle_models_request(self, request_id: str) -> None:
        base = self.base_url
        key = self.api_key

        def work() -> None:
            try:
                models_url, _ = api_urls(base)
                headers = {"Authorization": f"Bearer {key}"} if key else {}
                response = requests.get(models_url, headers=headers, timeout=6)
                response.raise_for_status()
                data = response.json()
                items = data.get("data", data if isinstance(data, list) else [])
                models = []
                for item in items:
                    if isinstance(item, dict):
                        name = item.get("id") or item.get("name")
                    else:
                        name = str(item)
                    if name:
                        models.append(str(name))
                self.models_ack.emit(request_id, sorted(set(models)))
            except requests.RequestException as exc:
                self.models_ack_error.emit(request_id, f"无法连接大模型服务：{exc}")

        threading.Thread(target=work, name="warmlink-models", daemon=True).start()

    def _run_request(self, request_id: str, payload: dict[str, Any], cancel: threading.Event) -> None:
        settings = payload or {}
        model = str(settings.get("model") or self.model or "")
        messages = settings.get("messages") or []
        image_path = str(settings.get("image_path") or "")
        temperature = settings.get("temperature", 0.7)
        # The service host owns the output limit.  A remote client must never
        # be able to override it with its own (possibly stale) 1024 default.
        max_tokens = self.max_tokens
        try:
            if image_path:
                try:
                    messages = attach_image_to_messages(messages, image_path)
                except (OSError, ValueError) as exc:
                    self.error.emit(request_id, f"无法读取图片：{exc}")
                    return
            _, chat_url = api_urls(self.base_url)
            body: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": float(temperature),
                "stream": True,
            }
            if max_tokens:
                body["max_tokens"] = int(max_tokens)
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            if not model:
                self.error.emit(request_id, "服务端还没有选择模型")
                return
            response = requests.post(
                chat_url,
                headers=headers,
                json=body,
                stream=True,
                timeout=(min(6, self.timeout_sec), self.timeout_sec),
            )
            if response.status_code >= 400:
                self.error.emit(request_id, f"HTTP {response.status_code}：{_short_error(response)}")
                return
            content_type = (response.headers.get("Content-Type") or "").lower()
            usage: dict[str, Any] = {}
            parts = 0
            pending: list[str] = []
            last_flush = time.monotonic()

            def flush() -> None:
                nonlocal parts, last_flush
                text = "".join(pending)
                pending.clear()
                if text:
                    self.delta.emit(request_id, text, parts)
                    parts += 1
                last_flush = time.monotonic()

            if "text/event-stream" in content_type or "application/x-ndjson" in content_type:
                for raw_line in response.iter_lines(decode_unicode=False, chunk_size=4096):
                    if cancel.is_set():
                        break
                    if not raw_line:
                        continue
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or line.startswith(":"):
                        continue
                    if line.startswith("data:"):
                        line = line[5:].strip()
                    if line == "[DONE]":
                        break
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(event.get("error"), (dict, str)):
                        err = event["error"]
                        message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                        flush()
                        self.error.emit(request_id, message)
                        return
                    if event.get("usage"):
                        usage = event["usage"]
                    chunk = _extract_delta(event)
                    if chunk:
                        pending.append(chunk)
                        if sum(len(part) for part in pending) >= 220 or time.monotonic() - last_flush >= 0.06:
                            flush()
                flush()
                if cancel.is_set():
                    self.error.emit(request_id, "已停止生成")
                    return
                self.done.emit(request_id, {"usage": usage, "parts": parts})
                return

            # Some local servers ignore stream=true and return a normal body.
            try:
                data = response.json()
            except ValueError:
                text = response.text
                if text:
                    self.delta.emit(request_id, text, 0)
                    self.done.emit(request_id, {"usage": {}, "parts": 1})
                else:
                    self.error.emit(request_id, "大模型返回了空响应")
                return
            if isinstance(data.get("error"), (dict, str)):
                err = data["error"]
                message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                self.error.emit(request_id, message)
                return
            text = _extract_delta(data)
            if text:
                self.delta.emit(request_id, text, 0)
            usage = data.get("usage") or {}
            self.done.emit(request_id, {"usage": usage, "parts": 1 if text else 0})
        except requests.Timeout:
            self.error.emit(request_id, f"大模型响应超时（{self.timeout_sec} 秒）")
        except requests.RequestException as exc:
            self.error.emit(request_id, f"请求大模型失败：{exc}")
        except Exception as exc:  # noqa: BLE001 - worker thread boundary
            log.exception("LLM request failed")
            self.error.emit(request_id, f"大模型请求异常：{exc}")
        finally:
            with self._lock:
                self._cancel.pop(request_id, None)


def _extract_delta(event: dict[str, Any]) -> str:
    """Handle OpenAI, Ollama and a few common local-server variants."""
    choices = event.get("choices")
    if isinstance(choices, list) and choices:
        choice = choices[0] or {}
        delta = choice.get("delta") or {}
        if isinstance(delta, dict):
            content = delta.get("content")
            if isinstance(content, str):
                return content
        message = choice.get("message") or {}
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                return content
        text = choice.get("text")
        if isinstance(text, str):
            return text
    for key in ("response", "content", "text"):
        value = event.get(key)
        if isinstance(value, str):
            return value
    message = event.get("message")
    if isinstance(message, dict) and isinstance(message.get("content"), str):
        return message["content"]
    return ""


def _short_error(response: requests.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict):
                return str(error.get("message") or error)[:300]
            if error:
                return str(error)[:300]
        return json.dumps(data, ensure_ascii=False)[:300]
    except ValueError:
        return (response.text or "未知错误")[:300]
