from __future__ import annotations

import os
import time
from pathlib import Path

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QDragEnterEvent, QDropEvent, QFont
from PyQt5.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..components import (
    Avatar,
    Card,
    ChatBubble,
    ChatInput,
    EmptyState,
    IconBadge,
    Pill,
    SectionHeader,
    StatItem,
)
from ..theme import COLORS, mono_font
from ..i18n import apply_language, t
from ...core.session import SessionController
from ...core.transfers import human_size


def _short_dir(path: str | Path) -> str:
    """Show the home directory as ~ so long Windows paths stay readable."""
    text = str(path)
    home = str(Path.home())
    if text.lower().startswith(home.lower()):
        return "~" + text[len(home):]
    return text


class Segmented(QWidget):
    changed = pyqtSignal(int)

    def __init__(self, labels: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Segmented")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(3)
        self.buttons: list[QPushButton] = []
        for index, label in enumerate(labels):
            button = QPushButton(label)
            button.setObjectName("Segment")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setProperty("role", "segment")
            button.clicked.connect(lambda _=False, i=index: self.select(i))
            layout.addWidget(button)
            self.buttons.append(button)
        self._index = 0
        self.select(0)

    def select(self, index: int) -> None:
        self._index = index
        for i, button in enumerate(self.buttons):
            button.setChecked(i == index)
        self.changed.emit(index)

    def current(self) -> int:
        return self._index


class DropZone(QFrame):
    files_dropped = pyqtSignal(list)
    browse_clicked = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(110)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(14)
        layout.addWidget(IconBadge("file", COLORS["amber"], 42), 0, Qt.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(3)
        title = QLabel("把文件拖到这里，或点击选择")
        title.setObjectName("DropTitle")
        subtitle = QLabel("支持图片、文档、压缩包等任意文件 · 分片校验后落盘")
        subtitle.setObjectName("Sub")
        subtitle.setWordWrap(True)
        text.addWidget(title)
        text.addWidget(subtitle)
        layout.addLayout(text, 1)
        self.button = QPushButton("选择文件")
        self.button.setProperty("role", "secondary")
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.clicked.connect(self.browse_clicked)
        layout.addWidget(self.button)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.browse_clicked.emit()
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("drag", True)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.setProperty("drag", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        self.setProperty("drag", False)
        self.style().unpolish(self)
        self.style().polish(self)
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        files = [path for path in paths if Path(path).is_file()]
        if files:
            self.files_dropped.emit(files)
            event.acceptProposedAction()


class TransferCard(QFrame):
    cancelled = pyqtSignal(str)

    def __init__(self, info: dict, direction: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("TransferCard")
        self.transfer_id = str(info.get("transfer_id", ""))
        self.direction = direction
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(7)
        top = QHBoxLayout()
        top.setSpacing(8)
        arrow = "↑" if direction == "send" else "↓"
        name = QLabel(f"{arrow}  {info.get('name', '文件')}")
        name.setObjectName("TransferName")
        name.setToolTip(str(info.get("name", "")))
        self.pill = Pill("准备中" if direction == "send" else "接收中", "warm")
        self.cancel_button = QPushButton("取消" if direction == "send" else "停止")
        self.cancel_button.setProperty("role", "ghost")
        self.cancel_button.setFixedHeight(26)
        self.cancel_button.setCursor(Qt.PointingHandCursor)
        self.cancel_button.clicked.connect(lambda: self.cancelled.emit(self.transfer_id))
        top.addWidget(name, 1)
        top.addWidget(self.pill)
        top.addWidget(self.cancel_button)
        layout.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(7)
        layout.addWidget(self.bar)
        bottom = QHBoxLayout()
        self.meta = QLabel(human_size(info.get("size", 0)))
        self.meta.setObjectName("Tiny")
        self.detail = QLabel("等待对端 …")
        self.detail.setObjectName("Tiny")
        self.detail.setAlignment(Qt.AlignRight)
        bottom.addWidget(self.meta)
        bottom.addStretch(1)
        bottom.addWidget(self.detail)
        layout.addLayout(bottom)

    def update_progress(self, info: dict) -> None:
        percent = float(info.get("percent", 0) or 0)
        self.bar.setValue(int(percent * 10))
        done = int(info.get("done", 0) or 0)
        size = int(info.get("size", 0) or 0)
        speed = float(info.get("speed", 0) or 0)
        self.meta.setText(f"{human_size(done)} / {human_size(size)}")
        parts = []
        if speed > 0:
            parts.append(f"{human_size(speed)}/s")
        eta = float(info.get("eta", 0) or 0)
        if eta > 0:
            parts.append(f"剩余 {int(eta)}s")
        self.detail.setText(" · ".join(parts) if parts else "传输中 …")
        self.pill.set_status("传输中", "info")

    def set_done(self, info: dict) -> None:
        self.bar.setValue(1000)
        self.pill.set_status("已完成", "success")
        size = int(info.get("size", 0) or 0)
        self.meta.setText(human_size(size))
        elapsed = float(info.get("elapsed", 0) or 0)
        self.detail.setText(f"用时 {elapsed:.1f}s" if elapsed else "已落盘")
        self.cancel_button.setVisible(False)

    def set_error(self, message: str) -> None:
        self.pill.set_status("失败", "danger")
        self.detail.setText(message)
        self.detail.setStyleSheet(f"color: {COLORS['danger']}; font-size: 8pt;")
        self.cancel_button.setVisible(False)


class TransparentPage(QWidget):
    notify = pyqtSignal(str)
    title = "串口透传"

    def __init__(self, session: SessionController, mode: str = "uart", parent=None) -> None:
        super().__init__(parent)
        self.session = session
        self.mode = mode
        self._bubble_by_id: dict[int, ChatBubble] = {}
        self._transfer_cards: dict[str, TransferCard] = {}
        self._chat_count = 0
        self._build()
        self._connect_session()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self.heading = QLabel("串口透传" if self.mode == "uart" else "USB 透传")
        self.heading.setObjectName("H1")
        self.subheading = QLabel(
            "USB-UART 桥接 · 921600 bps · 聊天 / 调试终端 / 文件"
            if self.mode == "uart"
            else "ESP32-S3 原生 USB CDC · 纯 USB 数据通道 · 聊天 / 调试终端 / 文件"
        )
        self.subheading.setObjectName("Sub")
        title_box.addWidget(self.heading)
        title_box.addWidget(self.subheading)
        header.addLayout(title_box, 1)
        self.link_pill = Pill("未连接", "neutral")
        self.peer_pill = Pill("等待配对", "neutral")
        header.addWidget(self.link_pill, 0, Qt.AlignVCenter)
        header.addWidget(self.peer_pill, 0, Qt.AlignVCenter)
        root.addLayout(header)

        self.segmented = Segmented(["聊天", "终端", "文件"])
        self.segmented.setFixedWidth(300)
        root.addWidget(self.segmented)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.stack.addWidget(self._build_chat())
        self.stack.addWidget(self._build_terminal())
        self.stack.addWidget(self._build_files())
        self.segmented.changed.connect(self.stack.setCurrentIndex)
        for widget in (self.link_pill, self.peer_pill, self.peer_name, self.send_hint):
            widget.setProperty("i18n_skip", True)

    def _build_chat(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        left = Card(margins=(0, 0, 0, 0), spacing=0)
        left.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        peer_bar = QFrame()
        peer_bar.setObjectName("PeerBar")
        peer_layout = QHBoxLayout(peer_bar)
        peer_layout.setContentsMargins(16, 10, 16, 10)
        peer_layout.setSpacing(10)
        self.peer_avatar = Avatar("友", COLORS["teal"], 38)
        peer_layout.addWidget(self.peer_avatar)
        peer_text = QVBoxLayout()
        peer_text.setSpacing(2)
        self.peer_name = QLabel("等待对端上线")
        self.peer_name.setObjectName("Strong")
        self.peer_meta = QLabel("两块 ESP32-S3 使用相同配对码即可自动互联")
        self.peer_meta.setObjectName("Tiny")
        peer_text.addWidget(self.peer_name)
        peer_text.addWidget(self.peer_meta)
        peer_layout.addLayout(peer_text, 1)
        self.latency = QLabel("— ms")
        self.latency.setObjectName("Tiny")
        peer_layout.addWidget(self.latency)
        left.add(peer_bar)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setObjectName("ChatScroll")
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.NoFrame)
        self.chat_container = QWidget()
        self.chat_layout = QVBoxLayout(self.chat_container)
        self.chat_layout.setContentsMargins(16, 12, 16, 12)
        self.chat_layout.setSpacing(4)
        self.chat_empty = EmptyState(
            "💬",
            "开始一段暖暖的对话",
            "连好核心板后，在下面输入消息。文字会经过 ESP-NOW 无线链路到达另一台电脑。",
        )
        self.chat_layout.addWidget(self.chat_empty)
        self.chat_layout.addStretch(1)
        self.chat_scroll.setWidget(self.chat_container)
        left.add(self.chat_scroll, 1)

        composer = QFrame()
        composer.setObjectName("Composer")
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(14, 10, 14, 10)
        composer_layout.setSpacing(8)
        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        attach = QPushButton("＋ 文件")
        attach.setProperty("role", "ghost")
        attach.setCursor(Qt.PointingHandCursor)
        attach.setToolTip("通过无线链路发送文件")
        attach.clicked.connect(self._pick_file)
        self.chat_input = ChatInput("输入消息，Enter 发送，Shift+Enter 换行 …")
        self.chat_input.submitted.connect(self._send_chat)
        send = QPushButton("发送")
        send.setProperty("role", "primary")
        send.setFixedWidth(82)
        send.setCursor(Qt.PointingHandCursor)
        send.clicked.connect(self._send_chat)
        input_row.addWidget(attach)
        input_row.addWidget(self.chat_input, 1)
        input_row.addWidget(send)
        hint = QHBoxLayout()
        hint.setContentsMargins(2, 0, 2, 0)
        hint_text = QLabel("聊天内容与文件都经核心板无线转发 · 不经过云端")
        hint_text.setObjectName("Tiny")
        self.send_hint = QLabel("")
        self.send_hint.setObjectName("Tiny")
        hint.addWidget(hint_text)
        hint.addStretch(1)
        hint.addWidget(self.send_hint)
        composer_layout.addLayout(input_row)
        composer_layout.addLayout(hint)
        left.add(composer)
        layout.addWidget(left, 1)

        side = QVBoxLayout()
        side.setSpacing(12)
        quick = Card(margins=(18, 15, 18, 15), spacing=10)
        quick.add(SectionHeader("链路概览", "实时状态"))
        grid = QHBoxLayout()
        grid.setSpacing(14)
        self.stat_rx = StatItem("接收", "0 B")
        self.stat_tx = StatItem("发送", "0 B")
        self.stat_latency = StatItem("延迟", "—")
        grid.addWidget(self.stat_rx)
        grid.addWidget(self.stat_tx)
        grid.addWidget(self.stat_latency)
        quick.body.addLayout(grid)
        self.link_detail = QLabel("选择端口并连接后，这里会显示速率与配对信息。")
        self.link_detail.setObjectName("Tiny")
        self.link_detail.setWordWrap(True)
        quick.body.addWidget(self.link_detail)
        side.addWidget(quick)

        tips = Card(soft=True, margins=(18, 15, 18, 15), spacing=8)
        tips.add(SectionHeader("小提示", "让连接更稳"))
        for text in (
            "• 两块板使用同一个配对码与信道，上电后 1–2 秒自动互联。",
            "• 串口模式请选择 USB-UART 端口（CH340/FTDI/CP210x）。",
            "• USB 模式请连接核心板标有 USB 的原生口，并在 Arduino 中开启 USB CDC On Boot。",
        ):
            label = QLabel(text)
            label.setObjectName("Body")
            label.setWordWrap(True)
            tips.body.addWidget(label)
        side.addWidget(tips)
        side.addStretch(1)
        layout.addLayout(side, 0)
        return page

    def _build_terminal(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        terminal_card = Card(margins=(0, 0, 0, 0), spacing=0)
        bar = QFrame()
        bar.setObjectName("TerminalBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(14, 8, 14, 8)
        bar_layout.setSpacing(8)
        bar_layout.addWidget(IconBadge("terminal", COLORS["dark"], 28))
        self.term_status = QLabel("原始串口 · 921600 8N1")
        self.term_status.setObjectName("TerminalHint")
        bar_layout.addWidget(self.term_status)
        bar_layout.addStretch(1)
        self.hex_mode = QCheckBox("HEX 发送")
        self.hex_mode.setObjectName("TerminalCheck")
        self.crlf_mode = QCheckBox("自动回车")
        self.crlf_mode.setObjectName("TerminalCheck")
        self.crlf_mode.setChecked(True)
        clear = QPushButton("清空")
        clear.setProperty("role", "terminal")
        clear.clicked.connect(lambda: self.term_output.clear())
        bar_layout.addWidget(self.hex_mode)
        bar_layout.addWidget(self.crlf_mode)
        bar_layout.addWidget(clear)
        terminal_card.add(bar)
        self.term_output = QPlainTextEdit()
        self.term_output.setObjectName("Terminal")
        self.term_output.setReadOnly(True)
        self.term_output.setMaximumBlockCount(6000)
        self.term_output.setFont(mono_font(10))
        self.term_output.setPlaceholderText(
            "串口数据会显示在这里。\n\n可以发送文本或 HEX；对端设备看到的是一段原始字节流。"
        )
        terminal_card.add(self.term_output, 1)
        input_bar = QFrame()
        input_bar.setObjectName("TerminalInputBar")
        input_layout = QHBoxLayout(input_bar)
        input_layout.setContentsMargins(12, 9, 12, 9)
        input_layout.setSpacing(8)
        prompt = QLabel("›")
        prompt.setObjectName("TerminalPrompt")
        self.term_input = QLineEdit()
        self.term_input.setObjectName("TerminalInput")
        self.term_input.setPlaceholderText("输入内容，Enter 发送")
        self.term_input.returnPressed.connect(self._send_terminal)
        send = QPushButton("发送")
        send.setProperty("role", "primary")
        send.setFixedWidth(76)
        send.clicked.connect(self._send_terminal)
        input_layout.addWidget(prompt)
        input_layout.addWidget(self.term_input, 1)
        input_layout.addWidget(send)
        terminal_card.body.addWidget(input_bar)
        layout.addWidget(terminal_card, 1)

        side = QVBoxLayout()
        side.setSpacing(12)
        note = Card(soft=True, margins=(18, 15, 18, 15), spacing=8)
        note.add(SectionHeader("关于调试终端", "应用层字节流"))
        text = QLabel(
            "此页把收到的 APP_TERM 字节原样显示，适合 AT 指令、日志观察和对端脚本调试。"
            "它不是虚拟 COM 口，第三方刷机工具无法直接打开。\n\n"
            "给核心板刷固件，请用 Arduino IDE 直接连接该板的 UART 或原生 USB 口；"
            "刷完后回到本工具连接同一端口即可透传。"
        )
        text.setObjectName("Body")
        text.setWordWrap(True)
        note.body.addWidget(text)
        side.addWidget(note)
        stats = Card(margins=(18, 15, 18, 15), spacing=8)
        stats.add(SectionHeader("本页统计", "自打开应用起"))
        self.term_rx = QLabel("接收 0 B")
        self.term_tx = QLabel("发送 0 B")
        for label in (self.term_rx, self.term_tx):
            label.setObjectName("Body")
            stats.body.addWidget(label)
        side.addWidget(stats)
        side.addStretch(1)
        layout.addLayout(side, 0)
        return page

    def _build_files(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        left = Card(margins=(18, 16, 18, 16), spacing=12)
        left.add(SectionHeader("无线文件传输", "512 B 分片 · 滑窗重传 · SHA-256 校验"))
        self.drop_zone = DropZone()
        self.drop_zone.files_dropped.connect(self._send_files)
        self.drop_zone.browse_clicked.connect(self._pick_file)
        left.body.addWidget(self.drop_zone)
        list_header = QHBoxLayout()
        list_header.addWidget(QLabel("传输记录"))
        list_header.itemAt(0).widget().setObjectName("Strong")
        list_header.addStretch(1)
        self.recv_dir_label = QLabel("")
        self.recv_dir_label.setObjectName("Tiny")
        list_header.addWidget(self.recv_dir_label)
        left.body.addLayout(list_header)
        self.transfer_scroll = QScrollArea()
        self.transfer_scroll.setWidgetResizable(True)
        self.transfer_scroll.setFrameShape(QFrame.NoFrame)
        self.transfer_container = QWidget()
        self.transfer_layout = QVBoxLayout(self.transfer_container)
        self.transfer_layout.setContentsMargins(0, 0, 0, 0)
        self.transfer_layout.setSpacing(8)
        self.transfer_empty = EmptyState("📦", "还没有传输记录", "拖入一个文件，体验无线传输。")
        self.transfer_layout.addWidget(self.transfer_empty)
        self.transfer_layout.addStretch(1)
        self.transfer_scroll.setWidget(self.transfer_container)
        left.body.addWidget(self.transfer_scroll, 1)
        layout.addWidget(left, 1)

        side = Card(margins=(18, 16, 18, 16), spacing=10)
        side.setFixedWidth(300)
        side.add(SectionHeader("接收设置", "文件落盘位置"))
        self.dir_value = QLabel(_short_dir(self.session.transfer.receive_dir))
        self.dir_value.setObjectName("Body")
        self.dir_value.setWordWrap(True)
        self.dir_value.setToolTip(str(self.session.transfer.receive_dir))
        side.body.addWidget(self.dir_value)
        choose = QPushButton("更改接收目录")
        choose.setProperty("role", "secondary")
        choose.clicked.connect(self._choose_dir)
        side.body.addWidget(choose)
        open_dir = QPushButton("打开接收目录")
        open_dir.setProperty("role", "ghost")
        open_dir.clicked.connect(self._open_dir)
        side.body.addWidget(open_dir)
        side.body.addSpacing(8)
        tip = QLabel(
            "先写 .warmlink-part 临时文件，SHA-256 校验通过后再落盘；"
            "中途断开不会留下半成品。"
        )
        tip.setObjectName("Tiny")
        tip.setWordWrap(True)
        side.body.addWidget(tip)
        side.body.addStretch(1)
        layout.addWidget(side, 0)
        return page

    # ---------------------------------------------------------------- session
    def retranslate(self) -> None:
        apply_language(self)
        self.heading.setText(t("串口透传" if self.mode == "uart" else "USB 透传"))
        self.subheading.setText(
            t("USB-UART 桥接 · 921600 bps · 聊天 / 调试终端 / 文件")
            if self.mode == "uart"
            else t("ESP32-S3 原生 USB CDC · 纯 USB 数据通道 · 聊天 / 调试终端 / 文件")
        )
        self.chat_input.edit.setPlaceholderText(
            t("输入消息，Enter 发送，Shift+Enter 换行 …")
        )
        if not self.session.transport.is_open:
            self.link_pill.set_status(t("未连接"), "neutral")
        elif self.session.ready:
            self.link_pill.set_status(t("设备就绪"), "success")
        else:
            self.link_pill.set_status(t("等待设备"), "warm")
        if self.session.peer:
            name = self.session.peer.get("nickname") or self.session.peer.get("name")
            if name:
                self.peer_name.setText(str(name))
            self.peer_pill.set_status(t("对端在线"), "success")
        else:
            self.peer_name.setText(t("等待对端上线"))
            self.peer_pill.set_status(t("等待配对"), "neutral")

    def _connect_session(self) -> None:
        s = self.session
        s.state_changed.connect(self._on_conn_state)
        s.chat_received.connect(self._on_chat_received)
        s.chat_delivered.connect(self._on_chat_delivered)
        s.terminal_received.connect(self._on_terminal)
        s.presence_changed.connect(self._on_presence)
        s.link_status.connect(self._on_link_status)
        s.stats_changed.connect(self._on_stats)
        s.file_send_started.connect(self._on_send_started)
        s.file_send_progress.connect(self._on_send_progress)
        s.file_send_done.connect(self._on_send_done)
        s.file_send_error.connect(self._on_send_error)
        s.file_recv_offer.connect(self._on_recv_offer)
        s.file_recv_progress.connect(self._on_recv_progress)
        s.file_recv_done.connect(self._on_recv_done)
        s.file_recv_error.connect(self._on_recv_error)
        self.recv_dir_label.setText(str(s.transfer.receive_dir))

    def _on_conn_state(self, state: str, detail: str) -> None:
        if state == "ready":
            self.link_pill.set_status("设备就绪", "success")
        elif state == "waiting":
            self.link_pill.set_status("等待设备", "warm")
        elif state in ("paired_offline", "unpaired"):
            self.link_pill.set_status("等待配对", "warm")
        elif state == "error":
            self.link_pill.set_status("连接失败", "danger")
        elif state == "closed":
            self.link_pill.set_status("未连接", "neutral")
        else:
            self.link_pill.set_status("连接中", "warm")

    def _scroll_bottom(self) -> None:
        bar = self.chat_scroll.verticalScrollBar()
        if bar.value() >= bar.maximum() - 120:
            from PyQt5.QtCore import QTimer

            QTimer.singleShot(10, lambda: bar.setValue(bar.maximum()))

    def _on_chat_received(self, info: dict) -> None:
        text = str(info.get("text", ""))
        nickname = str(info.get("from") or info.get("nickname") or "对端")
        color = str(info.get("color") or COLORS["teal"])
        self._add_bubble(text, mine=False, nickname=nickname, color=color)
        self._scroll_bottom()
        self.notify.emit(f"收到来自「{nickname}」的消息")

    def _add_bubble(self, text: str, *, mine: bool, nickname: str, color: str = COLORS["teal"]) -> ChatBubble:
        self.chat_empty.hide()
        bubble = ChatBubble(
            text,
            mine=mine,
            nickname=nickname,
            timestamp=time.strftime("%H:%M"),
            color=color,
        )
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, bubble)
        self._chat_count += 1
        return bubble

    def _send_chat(self) -> None:
        text = self.chat_input.text().strip()
        if not text:
            return
        frame_id = self.session.send_chat(text)
        if frame_id:
            bubble = self._add_bubble(text, mine=True, nickname="我", color=COLORS["coral"])
            bubble.set_status("发送中…")
            self._bubble_by_id[frame_id] = bubble
            self.chat_input.clear()
            self._scroll_bottom()
        else:
            self.notify.emit("消息未能发出：请先连接并等待配对")

    def _on_chat_delivered(self, frame_id: int, ok: bool, message: str) -> None:
        bubble = self._bubble_by_id.pop(frame_id, None)
        if bubble is not None:
            bubble.set_status("已送达 ✓" if ok else (message or "发送失败"), "success" if ok else "danger")

    def _on_presence(self, info: dict) -> None:
        name = str(info.get("nickname") or info.get("name") or "对端设备")
        self.peer_name.setText(name)
        mode = str(info.get("mode") or "").upper()
        peer = str(info.get("peer") or "")
        parts = []
        if mode:
            parts.append(f"{mode} 通道")
        if peer:
            parts.append(f"ID {peer[-6:]}")
        parts.append("ESP-NOW")
        self.peer_meta.setText(" · ".join(parts))
        self.peer_avatar.setStyleSheet(
            f"QFrame#Avatar {{ background: {COLORS['teal']}; border-radius: 19px; }}"
        )
        self.peer_pill.set_status("对端在线", "success")
        self.chat_empty.text.setText(f"「{name}」已在线。说声你好，开始无线对话吧。")

    def _on_link_status(self, info: dict) -> None:
        paired = bool(info.get("paired"))
        online = bool(info.get("online"))
        if paired and online:
            self.peer_pill.set_status("已配对 · 在线", "success")
        elif paired:
            self.peer_pill.set_status("已配对 · 离线", "warm")
        else:
            self.peer_pill.set_status("等待配对", "neutral")
        latency = info.get("latency_ms")
        if isinstance(latency, (int, float)) and latency >= 0:
            self.latency.setText(f"{latency:.1f} ms")
            self.stat_latency.set_value(f"{latency:.0f}")
        channel = info.get("channel")
        rssi = info.get("rssi")
        detail = []
        if channel:
            detail.append(f"信道 {channel}")
        if rssi:
            detail.append(f"RSSI {rssi} dBm")
        if info.get("peer"):
            detail.append(f"对端 {info['peer']}")
        if detail:
            self.link_detail.setText(" · ".join(detail))

    def _on_stats(self, stats: dict) -> None:
        rx = stats.get("rx_bytes", 0)
        tx = stats.get("tx_bytes", 0)
        self.stat_rx.set_value(human_size(rx))
        self.stat_tx.set_value(human_size(tx))
        self.term_rx.setText(f"接收 {human_size(rx)}")
        self.term_tx.setText(f"发送 {human_size(tx)}")

    # --------------------------------------------------------------- terminal
    def _on_terminal(self, data: bytes) -> None:
        try:
            text = data.decode("utf-8")
            shown = text
        except UnicodeDecodeError:
            shown = data.hex(" ")
        cursor = self.term_output.textCursor()
        cursor.movePosition(cursor.End)
        if self.term_output.toPlainText() and not self.term_output.toPlainText().endswith("\n"):
            cursor.insertText("\n")
        cursor.insertText(shown)
        self.term_output.setTextCursor(cursor)
        self.term_output.ensureCursorVisible()

    def _send_terminal(self) -> None:
        text = self.term_input.text()
        if not text:
            return
        if self.hex_mode.isChecked():
            cleaned = text.replace("0x", "").replace(",", " ").replace("-", " ")
            try:
                data = bytes.fromhex("".join(cleaned.split()))
            except ValueError:
                self.notify.emit("HEX 格式不正确，例如：48 65 6C 6C 6F")
                return
        else:
            data = text.encode("utf-8")
            if self.crlf_mode.isChecked():
                data += b"\r\n"
        if self.session.send_terminal(data, hex_mode=self.hex_mode.isChecked()):
            self.term_output.appendPlainText(f"› {text}")
            self.term_input.clear()

    # ------------------------------------------------------------------ files
    def _pick_file(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "选择要发送的文件")
        if paths:
            self._send_files(paths)

    def _send_files(self, paths: list[str]) -> None:
        for path in paths:
            transfer_id = self.session.start_file(path)
            if transfer_id:
                self.notify.emit(f"开始发送 {Path(path).name}")
            else:
                self.notify.emit("发送失败：请检查连接状态")

    def _card(self, transfer_id: str, info: dict, direction: str) -> TransferCard:
        card = self._transfer_cards.get(transfer_id)
        if card is None:
            self.transfer_empty.hide()
            card = TransferCard(info, direction)
            if direction == "send":
                card.cancelled.connect(self.session.transfer.cancel_send)
            else:
                card.cancelled.connect(self.session.transfer.cancel_recv)
            self._transfer_cards[transfer_id] = card
            self.transfer_layout.insertWidget(self.transfer_layout.count() - 1, card)
        return card

    def _on_send_started(self, info: dict) -> None:
        self._card(str(info.get("transfer_id", "")), info, "send")

    def _on_send_progress(self, info: dict) -> None:
        card = self._card(str(info.get("transfer_id", "")), info, "send")
        card.update_progress(info)

    def _on_send_done(self, info: dict) -> None:
        card = self._card(str(info.get("transfer_id", "")), info, "send")
        card.set_done(info)
        self.notify.emit(f"{info.get('name')} 发送完成")

    def _on_send_error(self, info: dict) -> None:
        card = self._card(str(info.get("transfer_id", "")), info, "send")
        card.set_error(str(info.get("error", "发送失败")))

    def _on_recv_offer(self, info: dict) -> None:
        self._card(str(info.get("transfer_id", "")), info, "receive")
        self.notify.emit(f"正在接收 {info.get('name')}")

    def _on_recv_progress(self, info: dict) -> None:
        transfer_id = str(info.get("transfer_id", ""))
        card = self._card(transfer_id, info, "receive")
        card.update_progress(info)

    def _on_recv_done(self, info: dict) -> None:
        card = self._card(str(info.get("transfer_id", "")), info, "receive")
        card.set_done(info)
        self.notify.emit(f"文件已保存：{info.get('path', info.get('name'))}")

    def _on_recv_error(self, info: dict) -> None:
        card = self._card(str(info.get("transfer_id", "")), info, "receive")
        card.set_error(str(info.get("error", "接收失败")))

    def _choose_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "选择接收目录", str(self.session.transfer.receive_dir))
        if directory:
            try:
                self.session.set_receive_dir(directory)
            except OSError as exc:
                self.notify.emit(f"无法使用该目录：{exc}")
                return
            self.dir_value.setText(_short_dir(directory))
            self.dir_value.setToolTip(directory)
            self.recv_dir_label.setText(directory)
            self.notify.emit("接收目录已更新")

    def _open_dir(self) -> None:
        path = str(self.session.transfer.receive_dir)
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except OSError as exc:
            self.notify.emit(f"无法打开目录：{exc}")


class UsbPage(TransparentPage):
    def __init__(self, session: SessionController, parent=None) -> None:
        super().__init__(session, "usb", parent)
