from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from .platform_support import config_home, is_linux, xdg_download_dir

APP_NAME = "WarmLink"
APP_VERSION = "1.3.8"
APP_CHANNEL = "stable"


def app_data_dir() -> Path:
    override = os.environ.get("WARMLINK_DATA_DIR")
    if override:
        path = Path(override).expanduser()
    else:
        path = config_home() / APP_NAME
        if is_linux():
            # WarmLink <=1.3.7 used ~/.warmlink on Linux when XDG_CONFIG_HOME
            # was not set.  Keep using it when it is the only existing profile
            # so upgrading does not silently lose the user's settings.
            legacy = Path.home() / f".{APP_NAME.lower()}"
            if not path.exists() and legacy.exists():
                path = legacy
    try:
        path.mkdir(parents=True, exist_ok=True)
        return path
    except OSError:
        fallback = Path(tempfile.gettempdir()) / APP_NAME
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def default_download_dir() -> Path:
    override = os.environ.get("WARMLINK_RECEIVE_DIR")
    if override:
        path = Path(override).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
            return path
        except OSError:
            pass
    if is_linux():
        # Respect localized desktop folders (e.g. ~/下载) before hardcoded names.
        candidates_base = []
        xdg_dir = xdg_download_dir()
        if xdg_dir is not None:
            candidates_base.append(xdg_dir)
        candidates_base.extend([Path.home() / "Downloads", Path.home() / "下载"])
        base = next((item for item in candidates_base if item.exists()), Path.home())
    else:
        downloads = Path.home() / "Downloads"
        base = downloads if downloads.exists() else Path.home()
    candidates = [base / APP_NAME, Path(tempfile.gettempdir()) / APP_NAME]
    try:
        candidates.insert(1, app_data_dir() / "received")
    except OSError:
        pass
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        except OSError:
            continue
    return Path(tempfile.gettempdir()) / APP_NAME


DEFAULT_CONFIG: dict[str, Any] = {
    "port": "",
    "baud": 921600,
    "pair_code": "WARM-LINK",
    "channel": 6,
    "nickname": "",
    "auto_connect": False,
    "last_mode": "uart",
    "ui_language": "zh",
    "receive_dir": "",
    "llm": {
        "role": "server",
        "base_url": "http://127.0.0.1:1234/v1",
        "api_key": "",
        "model": "",
        "temperature": 0.7,
        "max_tokens": 1024,
        "timeout_sec": 300,
        "system_prompt": "你是 WarmLink 无线大模型助手，回答简洁、准确，并使用用户的语言。",
    },
}


def _merge(base: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    result = json.loads(json.dumps(base))
    for key, value in (incoming or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (app_data_dir() / "config.json")
        self.data: dict[str, Any] = json.loads(json.dumps(DEFAULT_CONFIG))
        self.load()

    @property
    def directory(self) -> Path:
        return self.path.parent

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data = _merge(DEFAULT_CONFIG, raw)
        except FileNotFoundError:
            pass
        except (OSError, json.JSONDecodeError):
            # A broken config must never prevent the app from starting.
            self.data = json.loads(json.dumps(DEFAULT_CONFIG))
        raw_receive = str(self.data.get("receive_dir") or "")
        windows_path = bool(re.match(r"^[A-Za-z]:[\\/]", raw_receive))
        if not raw_receive or (is_linux() and windows_path):
            self.data["receive_dir"] = str(default_download_dir())
        else:
            try:
                Path(raw_receive).mkdir(parents=True, exist_ok=True)
            except OSError:
                self.data["receive_dir"] = str(default_download_dir())

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.data, ensure_ascii=False, indent=2)
            fd, tmp_name = tempfile.mkstemp(
                prefix="config-", suffix=".tmp", dir=str(self.path.parent)
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.replace(tmp_name, self.path)
            finally:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
        except OSError:
            # Read-only profile / sandbox: keep running with in-memory settings.
            return

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any, *, save: bool = True) -> None:
        self.data[key] = value
        if save:
            self.save()

    def llm(self) -> dict[str, Any]:
        llm = self.data.setdefault("llm", {})
        return llm

    def apply_llm(self, values: dict[str, Any]) -> None:
        self.data["llm"].update(values)
        self.save()
