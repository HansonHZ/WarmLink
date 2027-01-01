"""Cross-platform helpers for config locations, downloads and desktop opening.

The desktop application must behave the same on Windows and Linux without
falling back to Windows-only APIs.  Keep this module free of Qt imports so the
path helpers can be unit tested without a QApplication.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def is_windows() -> bool:
    return sys.platform.startswith("win")


def is_macos() -> bool:
    return sys.platform == "darwin"


def is_linux() -> bool:
    return sys.platform.startswith("linux")


def config_home() -> Path:
    """Return the base directory that holds per-user application folders."""
    if is_windows():
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        return Path(base).expanduser() if base else Path.home() / "AppData" / "Roaming"
    if is_macos():
        return Path.home() / "Library" / "Application Support"
    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base).expanduser()
    return Path.home() / ".config"


def xdg_download_dir() -> Path | None:
    """Read the localized download folder from XDG user-dirs.dirs."""
    if not is_linux():
        return None
    config_base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    user_dirs = config_base / "user-dirs.dirs"
    try:
        lines = user_dirs.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    home = str(Path.home())
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() != "XDG_DOWNLOAD_DIR":
            continue
        value = value.strip().strip('"').strip("'")
        value = value.replace("${HOME}", home).replace("$HOME", home)
        candidate = Path(value).expanduser()
        if candidate.exists() and candidate.is_dir():
            return candidate
    return None


def open_external_path(path: str | os.PathLike[str]) -> bool:
    """Open a file or directory with the platform's default handler.

    Qt's QDesktopServices is tried first by the UI wrapper.  This fallback is
    intentionally independent of Qt and covers desktops where Qt cannot find
    a portal/handler but ``xdg-open`` or ``open`` is available.
    """
    target = Path(path).expanduser()
    if not target.exists():
        return False
    try:
        if is_windows():
            starter = getattr(os, "startfile", None)
            if starter is None:
                return False
            starter(str(target))
            return True
        if is_macos():
            command = ["open", str(target)]
        else:
            opener = shutil.which("xdg-open")
            if opener:
                command = [opener, str(target)]
            else:
                gio = shutil.which("gio")
                if not gio:
                    return False
                command = [gio, "open", str(target)]
        subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True
    except (OSError, ValueError):
        return False


def fontconfig_families(lang: str | None = None) -> set[str] | None:
    """Return installed font families through fontconfig on Linux.

    Qt 5 builds shipped by some distributions can crash while enumerating the
    system font database (for example when a fallback fontconfig pattern has
    no charset).  Asking the fontconfig command line avoids that code path
    during startup.  ``lang`` limits the result to fonts supporting a language
    (for example ``"zh"``); strip fontconfig's alias list to real names.
    """
    if not is_linux():
        return None
    executable = shutil.which("fc-list")
    if not executable:
        return None
    command = [executable, "--format=%{family}\\n"]
    if lang:
        command.append(f":lang={lang}")
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    families: set[str] = set()
    for line in (result.stdout or "").splitlines():
        for name in line.split(","):
            name = name.strip()
            if name:
                families.add(name)
    return families
