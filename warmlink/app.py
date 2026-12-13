from __future__ import annotations

import logging
import logging.handlers
import sys
import tempfile
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QFontDatabase, QIcon
from PyQt5.QtWidgets import QApplication, QMessageBox

from . import __app_name__, __version__
from .core.config import Config
from .core.session import SessionController
from .ui.main_window import MainWindow
from .ui.theme import apply_theme


def _configure_logging(config: Config) -> None:
    log_dir: Path | None = None
    candidates = [
        config.directory / "logs",
        Path(tempfile.gettempdir()) / "WarmLink" / "logs",
    ]
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            log_dir = candidate
            break
        except OSError:
            continue

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if log_dir is not None:
        handler = logging.handlers.RotatingFileHandler(
            log_dir / "warmlink.log",
            maxBytes=2 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                "%Y-%m-%d %H:%M:%S",
            )
        )
        root.addHandler(handler)
    if sys.stderr:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter("%(levelname)-7s %(name)s: %(message)s"))
        root.addHandler(console)


def _choose_font() -> str:
    available = set(QFontDatabase().families())
    for family in (
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "PingFang SC",
        "Noto Sans CJK SC",
        "Segoe UI",
    ):
        if family in available:
            return family
    return QApplication.font().family()


def _app_icon() -> QIcon:
    icon_path = Path(__file__).resolve().parent.parent / "assets" / "warmlink.ico"
    if icon_path.exists():
        return QIcon(str(icon_path))
    return QIcon()


def run() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("WarmLink")
    app.setOrganizationName("WarmLink")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    apply_theme(app)
    app.setFont(QFont(_choose_font(), 10))
    icon = _app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    config = Config()
    _configure_logging(config)
    log = logging.getLogger("warmlink")
    log.info("WarmLink %s starting; config at %s", __version__, config.path)

    from .ui.i18n import manager as language_manager

    language_manager.set_language(str(config.get("ui_language", "zh")), config=None)

    session = SessionController(config)
    window = MainWindow(session)
    window.setWindowTitle(f"{__app_name__} · ESP32-S3 无线透传")
    if not icon.isNull():
        window.setWindowIcon(icon)
    window.show()

    def _excepthook(exc_type, exc_value, exc_tb):
        log.exception("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))
        QMessageBox.critical(
            window,
            "WarmLink 遇到问题",
            f"程序发生未处理的错误：\n\n{exc_value}\n\n日志已写入：\n{config.directory / 'logs' / 'warmlink.log'}",
        )

    sys.excepthook = _excepthook
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(run())
