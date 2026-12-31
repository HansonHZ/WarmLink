"""Open local documents/folders in the user's desktop environment."""

from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices

from ..core.platform_support import open_external_path


def open_path(path: str | Path) -> bool:
    """Open a local path with Qt first, then with the OS opener as fallback."""
    target = Path(path).expanduser()
    try:
        target = target.resolve()
    except OSError:
        pass
    if not target.exists():
        return False
    try:
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
            return True
    except Exception:  # noqa: BLE001 - a missing desktop portal must not crash
        pass
    return open_external_path(target)
