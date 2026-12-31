"""Offscreen English UI smoke test; keeps the Chinese screenshots untouched."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform.startswith("win"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("WARMLINK_DATA_DIR", str(ROOT / ".tmp" / "i18n"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from warmlink.core.config import Config  # noqa: E402
from warmlink.core.session import SessionController  # noqa: E402
from warmlink.ui.about_dialog import AboutDialog  # noqa: E402
from warmlink.ui.i18n import EN, manager  # noqa: E402
from warmlink.ui.main_window import MainWindow  # noqa: E402
from warmlink.ui.theme import apply_theme  # noqa: E402


def main() -> int:
    manager.set_language(EN)
    app = QApplication([])
    app.setStyle("Fusion")
    apply_theme(app)
    config = Config()
    config.set("auto_connect", False)
    session = SessionController(config)
    window = MainWindow(session)
    window.resize(1440, 1040)
    window.show()
    QTest.qWait(350)
    window._navigate(3)
    window.settings_page.role_combo.setCurrentIndex(0)
    window.settings_page._role_changed()
    window.settings_page.dir_edit.setText(r"C:\Users\demo\Downloads\WarmLink")
    window.settings_page.port_combo.addItem("COM5 · UART", "COM5")
    window.settings_page.port_combo.setCurrentIndex(0)
    QTest.qWait(250)
    out = ROOT / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    shot = out / "09-settings-en.png"
    window.grab().save(str(shot), "PNG")
    print("saved", shot)

    dialog = AboutDialog(window)
    dialog.show()
    QTest.qWait(250)
    about = out / "10-about-en.png"
    dialog.grab().save(str(about), "PNG")
    print("saved", about)
    dialog.close()
    window.close()
    session.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
