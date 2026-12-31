from __future__ import annotations

from pathlib import Path

from PyQt5.QtCore import QPoint, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizeGrip,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.config import APP_VERSION
from ..core.serial_link import PortInfo, scan_ports
from ..core.session import SessionController
from ..core.transfers import human_size
from .components import IconBadge, LogoMark, NavItem, NoWheelComboBox, Pill, Toast
from .about_dialog import AboutDialog
from .desktop import open_path
from .i18n import EN, ZH, apply_language, manager as language_manager, port_label, t
from .pages.llm_page import LLMPage
from .pages.settings_page import SettingsPage
from .pages.transparent import TransparentPage, UsbPage
from .theme import COLORS


class TitleBar(QFrame):
    minimize = pyqtSignal()
    maximize = pyqtSignal()
    close = pyqtSignal()
    language_toggle = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(54)
        self._drag_offset: QPoint | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 10, 8)
        layout.setSpacing(10)
        layout.addWidget(LogoMark(32))
        brand = QVBoxLayout()
        brand.setSpacing(0)
        title = QLabel("WarmLink 暖联")
        title.setObjectName("BrandTitle")
        title.setStyleSheet("font-size: 12pt; font-weight: 700;")
        sub = QLabel("ESP32-S3 无线透传工作台")
        sub.setObjectName("BrandSub")
        brand.addWidget(title)
        brand.addWidget(sub)
        layout.addLayout(brand)
        layout.addStretch(1)
        self.lang_button = QPushButton("EN" if language_manager.language == ZH else "中")
        self.lang_button.setObjectName("LangButton")
        self.lang_button.setFixedSize(42, 27)
        self.lang_button.setCursor(Qt.PointingHandCursor)
        self.lang_button.setToolTip(
            "Switch to English" if language_manager.language == ZH else "切换到中文"
        )
        self.lang_button.clicked.connect(self.language_toggle)
        layout.addWidget(self.lang_button, 0, Qt.AlignVCenter)
        version = Pill(f"v{APP_VERSION}", "neutral")
        layout.addWidget(version, 0, Qt.AlignVCenter)
        for text, slot, name in (
            ("—", self.minimize, "WinButton"),
            ("□", self.maximize, "WinButton"),
            ("×", self.close, "WinButtonClose"),
        ):
            button = QPushButton(text)
            button.setObjectName(name)
            button.setFixedSize(36, 30)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(slot)
            layout.addWidget(button)

    def refresh_language_button(self) -> None:
        self.lang_button.setText("EN" if language_manager.language == ZH else "中")
        self.lang_button.setToolTip(
            "Switch to English" if language_manager.language == ZH else "切换到中文"
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.window().frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            if self.window().isMaximized():
                return
            self.window().move(event.globalPos() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.maximize.emit()
        super().mouseDoubleClickEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, session: SessionController, parent=None) -> None:
        super().__init__(parent)
        self.session = session
        self.setWindowTitle("WarmLink 暖联 · ESP32-S3 无线透传")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setMinimumSize(1120, 720)
        self.resize(1320, 860)
        self._ports: list[PortInfo] = []
        self._pages: list[QWidget] = []
        self._nav_items: list[NavItem] = []
        self._last_state = ""
        self._last_detail = ""
        self._last_link: dict = {}
        self._build()
        for widget in (
            self.top_sub,
            self.status_text,
            self.side_status,
            self.firmware_text,
            self.connect_button,
            self.top_pill,
            self.pair_hint_label,
            self.stats_text,
        ):
            widget.setProperty("i18n_skip", True)
        self._connect()
        self._scan_ports()
        self._select_initial_page()
        self.toast = Toast(self)
        from PyQt5.QtCore import QTimer

        QTimer.singleShot(350, self._maybe_hint_usb)
        apply_language(self)
        for page in self._pages:
            retranslate = getattr(page, "retranslate", None)
            if retranslate is not None:
                retranslate()
        self._retranslate_dynamic()
        self.title_bar.refresh_language_button()
        language_manager.changed.connect(self._on_language_changed)

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.title_bar = TitleBar()
        self.title_bar.minimize.connect(self.showMinimized)
        self.title_bar.maximize.connect(self._toggle_maximize)
        self.title_bar.close.connect(self.close)
        self.title_bar.language_toggle.connect(self._toggle_language)
        outer.addWidget(self.title_bar)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_sidebar())
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self._build_topbar())
        self.stack = QStackedWidget()
        self.stack.setObjectName("PageHost")
        right.addWidget(self.stack, 1)
        right.addWidget(self._build_statusbar())
        row.addLayout(right, 1)
        outer.addLayout(row, 1)

        self.uart_page = TransparentPage(self.session, "uart")
        self.usb_page = UsbPage(self.session)
        self.llm_page = LLMPage(self.session)
        self.settings_page = SettingsPage(self.session)
        for page in (self.uart_page, self.usb_page, self.llm_page, self.settings_page):
            page.notify.connect(self._toast)
            self.stack.addWidget(page)
            self._pages.append(page)
        self.llm_page.open_settings.connect(lambda: self._navigate(3))
        self.settings_page.saved.connect(self._on_settings_saved)
        self.settings_page.open_docs.connect(self._open_docs)
        self.settings_page.open_about.connect(self._show_about)
        self.stack.currentChanged.connect(self._on_page_changed)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(236)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 18, 16, 14)
        layout.setSpacing(6)
        layout.addSpacing(4)
        caption = QLabel("工 作 模 式")
        caption.setObjectName("SidebarCaption")
        layout.addWidget(caption)
        layout.addSpacing(2)

        items = [
            ("uart", "串口透传", "聊天 · 调试 · 刷机 · 文件", "uart", COLORS["coral"]),
            ("usb", "USB 透传", "原生 USB 数据通道", "usb", COLORS["blue"]),
            ("llm", "无线大模型", "跨网络调用本地模型", "llm", COLORS["plum"]),
        ]
        for index, (key, title, subtitle, icon, color) in enumerate(items):
            item = NavItem(key, title, subtitle, icon, color)
            item.clicked.connect(lambda i=index: self._navigate(i))
            layout.addWidget(item)
            self._nav_items.append(item)
        layout.addSpacing(10)
        caption2 = QLabel("系 统")
        caption2.setObjectName("SidebarCaption")
        layout.addWidget(caption2)
        settings_item = NavItem("settings", "设置与关于", "连接 · 配对 · 模型 · 版本", "settings", COLORS["amber"])
        settings_item.clicked.connect(lambda: self._navigate(3))
        layout.addWidget(settings_item)
        self._nav_items.append(settings_item)
        layout.addStretch(1)
        pair_card = QFrame()
        pair_card.setObjectName("PairCard")
        pair_layout = QVBoxLayout(pair_card)
        pair_layout.setContentsMargins(13, 10, 13, 11)
        pair_layout.setSpacing(3)
        pair_title = QLabel("当前配对")
        pair_title.setObjectName("Tiny")
        pair_layout.addWidget(pair_title)
        self.pair_code_label = QLabel(str(self.session.config.get("pair_code", "WARM-LINK")))
        self.pair_code_label.setObjectName("PairCode")
        pair_layout.addWidget(self.pair_code_label)
        self.pair_hint_label = QLabel(
            f"信道 {self.session.config.get('channel', 6)} · ESP-NOW 点对点"
        )
        self.pair_hint_label.setObjectName("Tiny")
        pair_layout.addWidget(self.pair_hint_label)
        layout.addWidget(pair_card)
        layout.addSpacing(6)

        card = QFrame()
        card.setObjectName("ConnectCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(13, 11, 13, 11)
        card_layout.setSpacing(5)
        head = QHBoxLayout()
        head.setSpacing(7)
        self.side_dot = QLabel("●")
        self.side_dot.setStyleSheet(f"color: {COLORS['muted']}; font-size: 9pt;")
        head.addWidget(self.side_dot)
        side_title = QLabel("设备状态")
        side_title.setObjectName("Strong")
        side_title.setStyleSheet("font-size: 9pt;")
        head.addWidget(side_title)
        head.addStretch(1)
        card_layout.addLayout(head)
        self.side_status = QLabel("尚未连接核心板")
        self.side_status.setObjectName("PortStatus")
        self.side_status.setWordWrap(True)
        card_layout.addWidget(self.side_status)
        self.side_port = QLabel("COM—")
        self.side_port.setObjectName("SidebarFoot")
        card_layout.addWidget(self.side_port)
        layout.addWidget(card)
        layout.addSpacing(4)
        docs = QPushButton("使用说明  →")
        docs.setProperty("role", "ghost")
        docs.setCursor(Qt.PointingHandCursor)
        docs.clicked.connect(self._open_docs)
        layout.addWidget(docs)
        about = QPushButton("关于")
        about.setProperty("role", "ghost")
        about.setCursor(Qt.PointingHandCursor)
        about.clicked.connect(self._show_about)
        layout.addWidget(about)
        self.docs_button = docs
        self.about_button = about
        foot = QLabel(f"WarmLink v{APP_VERSION} · 协议 v1")
        foot.setObjectName("SidebarFoot")
        foot.setAlignment(Qt.AlignCenter)
        layout.addWidget(foot)
        return sidebar

    def _build_topbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(64)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 10, 24, 10)
        layout.setSpacing(8)
        text = QVBoxLayout()
        text.setSpacing(0)
        self.top_title = QLabel("工作台")
        self.top_title.setObjectName("Strong")
        self.top_sub = QLabel("选择端口后开始透传 · 当前：串口透传")
        self.top_sub.setObjectName("Tiny")
        text.addWidget(self.top_title)
        text.addWidget(self.top_sub)
        layout.addLayout(text, 1)

        self.port_combo = NoWheelComboBox()
        self.port_combo.setMinimumWidth(286)
        self.port_combo.setFixedHeight(36)
        self.port_combo.setToolTip("选择连接本机的 ESP32-S3 对应串口")
        layout.addWidget(self.port_combo)
        rescan = QPushButton("⟳")
        rescan.setObjectName("IconButton")
        rescan.setFixedSize(36, 36)
        rescan.setToolTip("重新扫描串口")
        rescan.setCursor(Qt.PointingHandCursor)
        rescan.clicked.connect(self._scan_ports)
        layout.addWidget(rescan)
        self.connect_button = QPushButton("连接")
        self.connect_button.setProperty("role", "primary")
        self.connect_button.setFixedSize(88, 36)
        self.connect_button.setCursor(Qt.PointingHandCursor)
        self.connect_button.clicked.connect(self._toggle_connection)
        layout.addWidget(self.connect_button)
        self.top_pill = Pill("未连接", "neutral")
        layout.addWidget(self.top_pill)
        return bar

    def _build_statusbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("StatusBar")
        bar.setFixedHeight(34)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(18, 2, 8, 2)
        layout.setSpacing(8)
        self.status_dot = QLabel("●")
        self.status_dot.setStyleSheet(f"color: {COLORS['muted']}; font-size: 8pt;")
        layout.addWidget(self.status_dot)
        self.status_text = QLabel("就绪 · 请选择串口并连接")
        self.status_text.setObjectName("Tiny")
        layout.addWidget(self.status_text)
        layout.addSpacing(12)
        self.stats_text = QLabel("↑ 0 B/s   ↓ 0 B/s")
        self.stats_text.setObjectName("Tiny")
        layout.addWidget(self.stats_text)
        layout.addStretch(1)
        self.firmware_text = QLabel("固件 —")
        self.firmware_text.setObjectName("Tiny")
        layout.addWidget(self.firmware_text)
        layout.addSpacing(10)
        latch = QLabel("ESP-NOW · 端到端")
        latch.setObjectName("Tiny")
        layout.addWidget(latch)
        grip = QSizeGrip(bar)
        grip.setFixedSize(16, 16)
        layout.addWidget(grip, 0, Qt.AlignBottom | Qt.AlignRight)
        return bar

    # ---------------------------------------------------------------- session
    def _connect(self) -> None:
        s = self.session
        s.state_changed.connect(self._on_state)
        s.ready_changed.connect(self._on_ready)
        s.link_status.connect(self._on_link_status)
        s.stats_changed.connect(self._on_stats)
        s.device_info.connect(self._on_device)
        s.activity.connect(self._on_activity)
        s.file_recv_done.connect(lambda info: self._toast(f"文件已接收：{info.get('name', '')}"))

    # ------------------------------------------------------------------ ports
    def _scan_ports(self, select: str | None = None) -> None:
        current = select or str(self.port_combo.currentData() or self.session.config.get("port", ""))
        self._ports = scan_ports()
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        if not self._ports:
            self.port_combo.addItem("没有发现串口设备 · 点击 ⟳ 重试", "")
        for port in self._ports:
            self.port_combo.addItem(port_label(port.label), port.device)
        index = self.port_combo.findData(current)
        if index >= 0:
            self.port_combo.setCurrentIndex(index)
        elif self._ports:
            preferred = [p for p in self._ports if p.kind == "usb"] if self.stack.currentIndex() == 1 else []
            pick = preferred[0] if preferred else self._ports[0]
            self.port_combo.setCurrentIndex(self.port_combo.findData(pick.device))
        self.port_combo.blockSignals(False)
        if current and index < 0 and self._ports:
            self._toast("上次使用的端口不在线，已选择当前可用端口")

    def _toggle_connection(self) -> None:
        if self.session.transport.is_open:
            self.session.disconnect()
            self._toast("已断开串口")
            return
        port = str(self.port_combo.currentData() or "")
        if not port:
            self._toast("请先选择一个串口")
            return
        baud = int(self.session.config.get("baud", 921600))
        self.session.connect_port(port, baud)
        self._toast(f"正在连接 {port} …")

    # ------------------------------------------------------------------- nav
    def _navigate(self, index: int) -> None:
        if index < 0 or index >= len(self._pages):
            return
        self.stack.setCurrentIndex(index)
        for i, item in enumerate(self._nav_items):
            item.set_active(i == index)
        subs = [
            t("选择端口后开始透传 · 当前：串口透传"),
            t("选择端口后开始透传 · 当前：USB 透传"),
            t("跨网络调用本地模型 · 当前：无线大模型"),
            t("连接、配对、模型与接收目录 · 当前：设置"),
        ]
        self.top_title.setText(t("工作台"))
        self.top_sub.setText(subs[index])
        if index in (0, 1):
            self.session.set_mode("uart" if index == 0 else "usb")

    def _select_initial_page(self) -> None:
        mode = str(self.session.config.get("last_mode", "uart"))
        self._navigate(1 if mode == "usb" else 0)

    def _on_page_changed(self, index: int) -> None:
        if index in (0, 1):
            self.session.set_mode("uart" if index == 0 else "usb")

    # --------------------------------------------------------------- statuses
    def _on_state(self, state: str, detail: str) -> None:
        self._last_state = state
        self._last_detail = detail
        colors = {
            "ready": COLORS["success"],
            "waiting": COLORS["amber"],
            "paired_offline": COLORS["amber"],
            "unpaired": COLORS["amber"],
            "error": COLORS["danger"],
            "closed": COLORS["muted"],
        }
        color = colors.get(state, COLORS["muted"])
        self.status_dot.setStyleSheet(f"color: {color}; font-size: 8pt;")
        self.side_dot.setStyleSheet(f"color: {color}; font-size: 9pt;")
        self.status_text.setText(t(detail))
        self.side_status.setText(t(detail))
        open_ = self.session.transport.is_open
        self.connect_button.setText(t("断开") if open_ else t("连接"))
        self.connect_button.setProperty("role", "danger" if open_ else "primary")
        self.connect_button.style().unpolish(self.connect_button)
        self.connect_button.style().polish(self.connect_button)
        if state == "ready":
            self.top_pill.set_status(t("设备就绪"), "success")
        elif state == "waiting":
            self.top_pill.set_status(t("等待设备"), "warm")
        elif state in ("paired_offline", "unpaired"):
            self.top_pill.set_status(t("等待配对"), "warm")
        elif state == "error":
            self.top_pill.set_status(t("连接失败"), "danger")
        elif state == "closed":
            self.top_pill.set_status(t("未连接"), "neutral")
        self.side_port.setText(self.session.port or "COM—")

    def _on_ready(self, ready: bool) -> None:
        if ready:
            self.top_pill.set_status(t("设备就绪"), "success")
            self.firmware_text.setText(t("固件 已握手"))
            self._toast(t("ESP32-S3 已就绪"))
        else:
            self.firmware_text.setText(t("固件 —"))

    def _on_link_status(self, info: dict) -> None:
        self._last_link = dict(info)
        paired = bool(info.get("paired"))
        online = bool(info.get("online"))
        if paired and online:
            self.top_pill.set_status(t("已配对 · 在线"), "success")
        elif paired:
            self.top_pill.set_status(t("已配对 · 离线"), "warm")
        else:
            self.top_pill.set_status(t("等待配对"), "neutral")
        if not self._last_link:
            self.top_pill.set_status(
                t("设备就绪") if self._last_state == "ready" else t("未连接"),
                "success" if self._last_state == "ready" else "neutral",
            )
        latency = info.get("latency_ms")
        if isinstance(latency, (int, float)):
            self.stats_text.setToolTip(f"链路延迟 {latency:.1f} ms")
        self.side_port.setText(self.session.port or "COM—")

    def _on_stats(self, stats: dict) -> None:
        self.stats_text.setText(
            f"↑ {human_size(stats.get('tx_rate', 0))}/s   ↓ {human_size(stats.get('rx_rate', 0))}/s"
        )

    def _on_device(self, info: dict) -> None:
        version = info.get("fw_version") or info.get("version") or "1.0.0"
        board = info.get("board") or "ESP32-S3"
        self.firmware_text.setText(
            t("固件 {version}").format(version=version)
            if language_manager.language == EN
            else f"{board} · 固件 {version}"
        )
        self._last_device = dict(info)
        if info.get("mode"):
            self.top_sub.setText(f"{self.top_sub.text()} · {info.get('mode', '').upper()}")

    def _on_activity(self, message: str, level: str) -> None:
        self._toast(message)

    def _toast(self, message: str) -> None:
        if not hasattr(self, "toast"):
            return
        self.toast.show_message(message)

    # --------------------------------------------------------------- settings
    def _on_settings_saved(self, values: dict) -> None:
        old_port = str(values.get("previous_port") or "")
        self._scan_ports(select=str(values.get("port", "")))
        self.llm_page.refresh_settings()
        self.settings_page.reload_language()
        if values.get("llm_changed") and self.session.ready:
            self.session.announce_presence()
        if values.get("pair_code"):
            self.pair_code_label.setText(str(values["pair_code"]))
            self.pair_hint_label.setText(
                t("信道 {channel} · ESP-NOW 点对点").format(
                    channel=values.get("channel", 6)
                )
            )
        if self.session.transport.is_open and values.get("port") and values.get("port") != old_port:
            self.session.disconnect()
            self.session.connect_port(str(values["port"]), int(values.get("baud", 921600)))
            self._toast(t("端口已变更，正在重新连接 …"))

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _open_docs(self) -> None:
        root = Path(__file__).resolve().parents[2]
        candidates = [
            root / "docs" / "USAGE.md",
            root / "docs" / "使用说明.md",
            Path.cwd() / "docs" / "USAGE.md",
        ]
        for path in candidates:
            if path.exists():
                if open_path(path):
                    return
                self._toast("无法调用系统程序打开说明，请手动打开 " + str(path))
                return
        self._toast("使用说明尚未生成，请查看 docs 目录")

    def _maybe_hint_usb(self) -> None:
        if self.session.config.get("last_mode") == "usb":
            self._toast(t("USB 透传请选择标有原生 USB 的端口，并确认固件已开启 USB CDC"))

    # --------------------------------------------------------------- language
    def _toggle_language(self) -> None:
        target = EN if language_manager.language == ZH else ZH
        language_manager.set_language(target, self.session.config)

    def _on_language_changed(self, _language: str) -> None:
        self.title_bar.refresh_language_button()
        apply_language(self)
        for page in self._pages:
            retranslate = getattr(page, "retranslate", None)
            if retranslate is not None:
                retranslate()
        self.settings_page.reload_language()
        self._retranslate_dynamic()

    def _retranslate_dynamic(self) -> None:
        self.top_title.setText(t("工作台"))
        index = self.stack.currentIndex() if hasattr(self, "stack") else 0
        subs = [
            t("选择端口后开始透传 · 当前：串口透传"),
            t("选择端口后开始透传 · 当前：USB 透传"),
            t("跨网络调用本地模型 · 当前：无线大模型"),
            t("连接、配对、模型与接收目录 · 当前：设置"),
        ]
        if 0 <= index < len(subs):
            self.top_sub.setText(subs[index])
        self.connect_button.setText(
            t("断开") if self.session.transport.is_open else t("连接")
        )
        state_text = {
            "ready": t("设备就绪"),
            "waiting": t("等待设备"),
            "paired_offline": t("已配对 · 离线"),
            "unpaired": t("等待配对"),
            "error": t("连接失败"),
            "closed": t("未连接"),
        }.get(self._last_state)
        if state_text:
            self.status_text.setText(state_text)
            self.side_status.setText(state_text)
        elif self._last_detail:
            self.status_text.setText(t(self._last_detail))
            self.side_status.setText(t(self._last_detail))
        else:
            self.status_text.setText(t("就绪 · 请选择串口并连接"))
            self.side_status.setText(t("尚未连接核心板"))
        if self.session.transport.is_open and self._last_state == "ready":
            self.firmware_text.setText(t("固件 已握手"))
        else:
            self.firmware_text.setText(t("固件 —"))
        if self._last_link:
            paired = bool(self._last_link.get("paired"))
            online = bool(self._last_link.get("online"))
            if paired and online:
                self.top_pill.set_status(t("已配对 · 在线"), "success")
            elif paired:
                self.top_pill.set_status(t("已配对 · 离线"), "warm")
            elif self._last_state in ("ready", "waiting"):
                self.top_pill.set_status(t("设备就绪"), "success")
            else:
                self.top_pill.set_status(t("等待配对"), "neutral")
        else:
            self.top_pill.set_status(
                t("设备就绪") if self._last_state == "ready" else t("未连接"),
                "success" if self._last_state == "ready" else "neutral",
            )
        channel = self.session.config.get("channel", 6)
        self.pair_hint_label.setText(
            t("信道 {channel} · ESP-NOW 点对点").format(channel=channel)
        )

    def _show_about(self) -> None:
        dialog = AboutDialog(self)
        dialog.open_docs.connect(self._open_docs)
        dialog.exec_()

    # ------------------------------------------------------------------ close
    def closeEvent(self, event) -> None:  # noqa: N802
        self.session.shutdown()
        super().closeEvent(event)
