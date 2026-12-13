from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ..core.config import APP_VERSION
from .components import IconBadge
from .i18n import EN, manager, t
from .theme import COLORS


class AuthorRow(QFrame):
    def __init__(self, initial: str, name: str, role: str, color: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("AuthorRow")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(11)
        badge = QLabel(initial)
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(34, 34)
        badge.setStyleSheet(
            f"background: {color}; color: white; border-radius: 10px;"
            "font-size: 13pt; font-weight: 700;"
        )
        layout.addWidget(badge)
        text = QVBoxLayout()
        text.setSpacing(1)
        title = QLabel(name)
        title.setObjectName("Strong")
        sub = QLabel(role)
        sub.setObjectName("Tiny")
        text.addWidget(title)
        text.addWidget(sub)
        layout.addLayout(text, 1)


class AboutDialog(QDialog):
    open_docs = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("AboutDialog")
        self.setWindowTitle(t("关于 WarmLink"))
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setMaximumWidth(560)
        self._build()
        self.resize(540, 500)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(IconBadge("chat", COLORS["coral"], 52))
        text = QVBoxLayout()
        text.setSpacing(2)
        name = QLabel("WarmLink" if manager.language == EN else "WarmLink 暖联")
        name.setObjectName("H1")
        version = QLabel(f"v{APP_VERSION} · ESP32-S3 Wireless Bridge")
        version.setObjectName("Tiny")
        text.addWidget(name)
        text.addWidget(version)
        head.addLayout(text, 1)
        root.addLayout(head)

        intro = QLabel(
            (
                "Two ESP32-S3 boards form a point-to-point ESP-NOW link, bridging UART, "
                "USB and LLM traffic between two computers. Chat, files and prompts stay "
                "between the boards — never in the cloud.\n\n"
                "WarmLink is an open, local-first wireless workbench: pair once, then use "
                "the serial bridge, native USB bridge and LLM bridge without a router."
            )
            if manager.language == EN
            else (
                "两支 ESP32-S3 通过 ESP-NOW 点对点直连，为两台电脑搭起串口、USB 与"
                "大模型三条通道。聊天、文件与提示词只在两块核心板之间飞行，不经过云端。\n\n"
                "WarmLink 是一个本地优先的无线工作台：一次配对，之后无需路由器，"
                "即可使用串口、原生 USB 与大模型三条通道。"
            )
        )
        intro.setObjectName("Body")
        intro.setWordWrap(True)
        root.addWidget(intro)

        author_caption = QLabel(t("作者"))
        author_caption.setObjectName("SidebarCaption")
        root.addWidget(author_caption)
        root.addWidget(
            AuthorRow("D", "deepseek大肥鱼", t("架构与实现"), COLORS["coral"])
        )
        root.addWidget(AuthorRow("H", "HansonHZ", t("产品与硬件验证"), COLORS["teal"]))

        protocol = QLabel(
            "ESP32-S3 · ESP-NOW · USB CDC · UART 921600 · Protocol v1"
        )
        protocol.setObjectName("Tiny")
        protocol.setWordWrap(True)
        root.addWidget(protocol)
        root.addStretch(1)

        actions = QHBoxLayout()
        docs = QPushButton(t("打开使用说明"))
        docs.setProperty("role", "secondary")
        docs.clicked.connect(self.open_docs)
        close = QPushButton(t("关闭"))
        close.setProperty("role", "primary")
        close.clicked.connect(self.accept)
        actions.addWidget(docs)
        actions.addStretch(1)
        actions.addWidget(close)
        root.addLayout(actions)
