from __future__ import annotations

import time
from pathlib import Path
from uuid import uuid4

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QImage, QImageReader, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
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
    MarkdownBubble,
    Pill,
    SectionHeader,
)
from ..theme import COLORS
from ..i18n import apply_language, t
from ...core.session import SessionController


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                text = str(part.get("text", "")).strip()
                if text:
                    parts.append(text)
        return " ".join(parts)
    return str(content or "")


class LLMPage(QWidget):
    notify = pyqtSignal(str)
    open_settings = pyqtSignal()
    title = "无线大模型"

    def __init__(self, session: SessionController, parent=None) -> None:
        super().__init__(parent)
        self.session = session
        self._history: list[dict] = []
        self._assistant: dict[str, MarkdownBubble] = {}
        self._request_bubbles: dict[str, ChatBubble] = {}
        self._active_request = ""
        self._is_server = str(session.config.llm().get("role", "server")) == "server"
        self._wait_timer = QTimer(self)
        self._wait_timer.setSingleShot(True)
        self._wait_timer.timeout.connect(self._on_wait_timeout)
        self._server_requests = 0
        self._image_path: Path | None = None
        self._server_info: dict = {}
        self._pending_transfer = ""
        self._pending_prompt = ""
        self._last_user_bubble: ChatBubble | None = None
        self._build()
        for widget in (
            self.role_pill,
            self.link_pill,
            self.model_title,
            self.state_hint,
            self.temp_hint,
            self.role_name,
            self.role_desc,
            self.server_url,
            self.ready_value,
            self.peer_value,
            self.rssi_value,
            self.requests_value,
        ):
            widget.setProperty("i18n_skip", True)
        self._connect()
        self.refresh_settings()

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        heading = QLabel("无线大模型")
        heading.setObjectName("H1")
        sub = QLabel("跨网络 · 经 ESP-NOW 转发 · 兼容 LM Studio / Ollama 的 OpenAI 接口")
        sub.setObjectName("Sub")
        title_box.addWidget(heading)
        title_box.addWidget(sub)
        header.addLayout(title_box, 1)
        self.role_pill = Pill("服务端", "warm")
        self.link_pill = Pill("等待设备", "neutral")
        header.addWidget(self.role_pill)
        header.addWidget(self.link_pill)
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_chat(), 1)
        body.addWidget(self._build_side(), 0)
        root.addLayout(body, 1)

    def _build_chat(self) -> QWidget:
        card = Card(margins=(0, 0, 0, 0), spacing=0)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        top = QFrame()
        top.setObjectName("PeerBar")
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(14, 9, 14, 9)
        top_layout.setSpacing(10)
        top_layout.addWidget(Avatar("AI", COLORS["plum"], 36))
        info = QVBoxLayout()
        info.setSpacing(1)
        self.model_title = QLabel("等待选择模型")
        self.model_title.setObjectName("Strong")
        self.endpoint = QLabel("http://127.0.0.1:1234/v1")
        self.endpoint.setObjectName("Tiny")
        info.addWidget(self.model_title)
        info.addWidget(self.endpoint)
        top_layout.addLayout(info, 1)
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setMinimumWidth(240)
        self.model_combo.setPlaceholderText("模型名称")
        self.model_combo.currentTextChanged.connect(self._on_model_changed)
        refresh = QPushButton("刷新")
        refresh.setProperty("role", "secondary")
        refresh.setFixedHeight(34)
        refresh.clicked.connect(self._refresh_models)
        top_layout.addWidget(self.model_combo)
        top_layout.addWidget(refresh)
        card.add(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setObjectName("ChatScroll")
        self.container = QWidget()
        self.chat_layout = QVBoxLayout(self.container)
        self.chat_layout.setContentsMargins(18, 14, 18, 14)
        self.chat_layout.setSpacing(6)
        self.empty = EmptyState(
            "✦",
            "让另一台电脑的算力，穿过空气来到这里",
            "一台电脑运行 LM Studio 或 Ollama 作为服务端；另一台电脑连接自己的 ESP32-S3，"
            "即可在完全不同的网络里使用它的大模型。",
        )
        self.chat_layout.addWidget(self.empty)
        self.chat_layout.addStretch(1)
        self.scroll.setWidget(self.container)
        card.add(self.scroll, 1)

        composer = QFrame()
        composer.setObjectName("Composer")
        composer_layout = QVBoxLayout(composer)
        composer_layout.setContentsMargins(14, 10, 14, 10)
        composer_layout.setSpacing(7)
        self.image_bar = QFrame()
        self.image_bar.setObjectName("ImageChip")
        image_bar_layout = QHBoxLayout(self.image_bar)
        image_bar_layout.setContentsMargins(6, 5, 6, 5)
        image_bar_layout.setSpacing(8)
        self.image_thumb = QLabel()
        self.image_thumb.setFixedSize(58, 44)
        self.image_thumb.setObjectName("ImageThumb")
        self.image_name = QLabel("")
        self.image_name.setObjectName("Tiny")
        remove_image = QPushButton("移除")
        remove_image.setProperty("role", "ghost")
        remove_image.setFixedHeight(26)
        remove_image.clicked.connect(self._clear_image)
        image_bar_layout.addWidget(self.image_thumb)
        image_bar_layout.addWidget(self.image_name, 1)
        image_bar_layout.addWidget(remove_image)
        self.image_bar.hide()
        composer_layout.addWidget(self.image_bar)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.attach_button = QPushButton("＋ 图片")
        self.attach_button.setProperty("role", "chip")
        self.attach_button.setFixedHeight(34)
        self.attach_button.setToolTip("选择一张图片，随问题一起发送给视觉模型")
        self.attach_button.clicked.connect(self._pick_image)
        self.chat_input = ChatInput("问点什么… Enter 发送，Shift+Enter 换行")
        self.chat_input.submitted.connect(self._send)
        self.send_button = QPushButton("发送")
        self.send_button.setProperty("role", "primary")
        self.send_button.setFixedWidth(82)
        self.send_button.clicked.connect(self._send_or_stop)
        row.addWidget(self.attach_button)
        row.addWidget(self.chat_input, 1)
        row.addWidget(self.send_button)
        composer_layout.addLayout(row)
        bottom = QHBoxLayout()
        self.state_hint = QLabel("正在检查设备与模型 …")
        self.state_hint.setObjectName("Tiny")
        bottom.addWidget(self.state_hint, 1)
        self.temp_hint = QLabel("")
        self.temp_hint.setObjectName("Tiny")
        bottom.addWidget(self.temp_hint)
        composer_layout.addLayout(bottom)
        card.add(composer)
        self.composer = composer
        return card

    def _build_side(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setFixedWidth(292)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side = QWidget()
        layout = QVBoxLayout(side)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(12)

        role_card = Card(margins=(16, 14, 16, 14), spacing=9)
        role_card.add(SectionHeader("本机角色", "决定谁提供模型"))
        role_row = QHBoxLayout()
        role_row.setSpacing(9)
        self.role_icon = IconBadge("llm", COLORS["plum"], 34)
        role_text = QVBoxLayout()
        role_text.setSpacing(1)
        self.role_name = QLabel("模型服务端")
        self.role_name.setObjectName("Strong")
        self.role_desc = QLabel("本机运行 LM Studio / Ollama，等待远端调用。")
        self.role_desc.setObjectName("Tiny")
        self.role_desc.setWordWrap(True)
        role_text.addWidget(self.role_name)
        role_text.addWidget(self.role_desc)
        role_row.addWidget(self.role_icon)
        role_row.addLayout(role_text, 1)
        role_card.body.addLayout(role_row)
        self.server_url = QLabel("")
        self.server_url.setObjectName("Tiny")
        self.server_url.setWordWrap(True)
        role_card.body.addWidget(self.server_url)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        change = QPushButton("切换角色")
        change.setProperty("role", "secondary")
        change.clicked.connect(self.open_settings)
        test = QPushButton("测试")
        test.setProperty("role", "ghost")
        test.clicked.connect(self._test_server)
        buttons.addWidget(change)
        buttons.addWidget(test)
        role_card.body.addLayout(buttons)
        layout.addWidget(role_card)

        mode_card = Card(soft=True, margins=(16, 14, 16, 14), spacing=6)
        mode_card.add(SectionHeader("通道状态", "端到端加密由配对码隔离"))
        self.ready_value = QLabel("等待连接")
        self.ready_value.setObjectName("Body")
        self.peer_value = QLabel("对端：—")
        self.peer_value.setObjectName("Tiny")
        self.rssi_value = QLabel("RSSI：—")
        self.rssi_value.setObjectName("Tiny")
        self.requests_value = QLabel("本次会话请求：0")
        self.requests_value.setObjectName("Tiny")
        mode_card.body.addWidget(self.ready_value)
        mode_card.body.addWidget(self.peer_value)
        mode_card.body.addWidget(self.rssi_value)
        mode_card.body.addWidget(self.requests_value)
        layout.addWidget(mode_card)

        usage_card = Card(margins=(16, 14, 16, 14), spacing=7)
        usage_card.add(SectionHeader("使用建议", "让回答更稳定"))
        usage = QLabel(
            "• 服务端先加载模型，Ollama 用 ollama serve 启动。\n"
            "• LM Studio 打开 Local Server，端口默认 1234。\n"
            "• 视觉对话请选择支持图片的模型，如 qwen2.5-vl、llava。\n"
            "• 无线带宽有限，长回答分段到达属正常现象。"
        )
        usage.setObjectName("Tiny")
        usage.setWordWrap(True)
        usage_card.body.addWidget(usage)
        layout.addWidget(usage_card)
        layout.addStretch(1)

        clear = QPushButton("清空当前对话")
        clear.setProperty("role", "ghost")
        clear.clicked.connect(self._clear_chat)
        layout.addWidget(clear)
        scroll.setWidget(side)
        return scroll

    # ---------------------------------------------------------------- signals
    def _connect(self) -> None:
        s = self.session
        s.llm_started.connect(self._on_started)
        s.llm_delta.connect(self._on_delta)
        s.llm_done.connect(self._on_done)
        s.llm_error.connect(self._on_error)
        s.llm_models.connect(self._on_models)
        s.llm_model_info.connect(self._on_model_info)
        s.ready_changed.connect(self._on_ready)
        s.link_status.connect(self._on_link)
        s.presence_changed.connect(self._on_presence)
        s.llm_server_activity.connect(self._on_server_activity)
        s.llm.request_seen.connect(self._on_request_seen)
        s.transfer.send_done.connect(self._on_image_sent)
        s.transfer.send_error.connect(self._on_image_failed)
        s.transfer.send_progress.connect(self._on_image_progress)

    def refresh_settings(self) -> None:
        llm = self.session.config.llm()
        was_server = self._is_server
        self._is_server = str(llm.get("role", "server")) == "server"
        if was_server and not self._is_server:
            self._server_info = {}
        elif self._is_server:
            self._server_info = {
                "model": str(llm.get("model") or ""),
                "max_tokens": int(llm.get("max_tokens") or 1024),
                "timeout_sec": int(llm.get("timeout_sec") or 300),
            }
        self.endpoint.setText(str(llm.get("base_url", "")))
        if self._is_server:
            self.temp_hint.setText(
                f"{t('温度')} {llm.get('temperature', 0.7)} · {t('回复上限')} {llm.get('max_tokens', 1024)} tokens"
                f" · {t('回复超时')} {llm.get('timeout_sec', 300)}s"
            )
        else:
            self.temp_hint.setText(self._limit_hint())
        if self._is_server:
            self.role_pill.set_status(t("服务端"), "warm")
            self.role_name.setText(t("模型服务端"))
            self.role_desc.setText(t("本机运行 LM Studio / Ollama，等待远端调用。"))
            self.server_url.setText(
                f"{t('监听地址')}：{llm.get('base_url', '')}"
            )
            self.chat_input.setEnabled(False)
            self.chat_input.edit.setPlaceholderText(
                t("服务端模式：远端请求会显示在这里，可在设置中切换为客户端")
            )
            self.state_hint.setText(t("服务端待命：另一台电脑发来的对话会实时显示"))
            self.send_button.setText(t("等待"))
            self.send_button.setEnabled(False)
        else:
            self.role_pill.set_status(t("客户端"), "success")
            self.role_name.setText(t("模型客户端"))
            self.role_desc.setText(t("通过 ESP32-S3 无线链路调用另一台电脑的大模型。"))
            self.server_url.setText(t("请求将经过核心板转发到对端服务端"))
            self.chat_input.setEnabled(True)
            self.chat_input.edit.setPlaceholderText(
                t("问点什么… Enter 发送，Shift+Enter 换行")
            )
            self.state_hint.setText(t("准备就绪后即可向对端模型提问"))
            self.send_button.setText(t("发送"))
            self.send_button.setEnabled(True)
        model = str(self._server_info.get("model") or llm.get("model") or "") if not self._is_server else str(
            llm.get("model") or ""
        )
        self.model_combo.blockSignals(True)
        index = self.model_combo.findText(model) if model else -1
        if index >= 0:
            self.model_combo.setCurrentIndex(index)
        elif model:
            self.model_combo.setCurrentText(model)
            if self.model_combo.lineEdit():
                self.model_combo.lineEdit().setCursorPosition(0)
        self.model_combo.blockSignals(False)
        self.model_title.setText(model or t("等待选择模型"))
        self.attach_button.setEnabled(not self._is_server)
        self._refresh_models(silent=True)

    def retranslate(self) -> None:
        apply_language(self)
        self.chat_input.edit.setPlaceholderText(
            t("问点什么… Enter 发送，Shift+Enter 换行")
        )
        self.refresh_settings()

    def _limit_hint(self) -> str:
        info = self._server_info
        if info.get("max_tokens"):
            timeout = (
                f" · {t('超时')} {info['timeout_sec']}s"
                if info.get("timeout_sec")
                else ""
            )
            return (
                f"{t('服务端回复上限')} {info['max_tokens']} tokens{timeout}"
                f" · {t('上下文由模型决定')}"
            )
        return t("回复上限由服务端决定 · 刷新模型列表后同步")

    def _on_model_info(self, info: dict) -> None:
        """Metadata announced by the service host (or its model-list reply)."""
        if not isinstance(info, dict):
            return
        if self._is_server:
            # Local server: only reflect the configured output limit.
            llm = self.session.config.llm()
            self._server_info = {
                "model": str(llm.get("model") or ""),
                "max_tokens": int(llm.get("max_tokens") or 1024),
                "timeout_sec": int(llm.get("timeout_sec") or 300),
            }
        else:
            model = str(info.get("model") or "").strip()
            limits = dict(self._server_info)
            if model:
                limits["model"] = model
            if info.get("max_tokens"):
                limits["max_tokens"] = int(info["max_tokens"])
            if info.get("timeout_sec"):
                limits["timeout_sec"] = int(info["timeout_sec"])
            self._server_info = limits
            if model and model != self.model_title.text():
                self.model_title.setText(model)
                self.model_combo.blockSignals(True)
                if self.model_combo.findText(model) < 0:
                    self.model_combo.addItem(model)
                self.model_combo.setCurrentText(model)
                if self.model_combo.lineEdit():
                    self.model_combo.lineEdit().setCursorPosition(0)
                self.model_combo.blockSignals(False)
                self.session.config.llm()["model"] = model
                self.session.config.save()
        self.temp_hint.setText(self._limit_hint() if not self._is_server else (
            f"温度 {self.session.config.llm().get('temperature', 0.7)}"
            f" · 回复上限 {self._server_info.get('max_tokens', 1024)} tokens"
            f" · 超时 {self._server_info.get('timeout_sec', 300)}s"
        ))

    def _on_model_changed(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        self.session.config.llm()["model"] = text
        self.session.config.save()
        if not self._is_server:
            self._server_info["model"] = text
        self.model_title.setText(text)

    # ----------------------------------------------------------------- models
    def _refresh_models(self, silent: bool = False) -> None:
        if self._is_server:
            self.session.llm.fetch_models()
        else:
            if not self.session.ready:
                if not silent:
                    self.notify.emit("设备尚未就绪，无法获取对端模型列表")
                return
            self.session.request_models()
        if not silent:
            self.notify.emit("正在获取模型列表 …")

    def _on_models(self, request_id: str, models: list) -> None:
        names = [str(name) for name in (models or []) if str(name).strip()]
        if not names:
            if not self._is_server:
                self.notify.emit("对端没有返回模型，请检查服务端是否加载模型")
            return
        current = self.model_combo.currentText().strip()
        saved = str(
            (self._server_info.get("model") if not self._is_server else "")
            or self.session.config.llm().get("model")
            or ""
        ).strip()
        pick = saved or current or names[0]
        # Keep an explicitly configured model even when the server list is
        # temporarily unavailable or uses a different display name.
        if pick not in names:
            names.insert(0, pick)
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(names)
        self.model_combo.setCurrentText(pick)
        if self.model_combo.lineEdit():
            self.model_combo.lineEdit().setCursorPosition(0)
        self.model_combo.blockSignals(False)
        self.model_title.setText(pick)
        if pick != saved:
            self.session.config.llm()["model"] = pick
            self.session.config.save()

    def _test_server(self) -> None:
        if self._is_server:
            self.session.llm.fetch_models()
            self.notify.emit("正在测试本地大模型服务 …")
        else:
            if self.session.ready:
                self.session.request_models()
                self.notify.emit("已向对端请求测试模型列表 …")
            else:
                self.notify.emit("请先连接核心板并等待配对")

    # ------------------------------------------------------------------- chat
    def _send_or_stop(self) -> None:
        if self._pending_transfer:
            self._cancel_image_transfer("已取消发送图片")
        elif self._active_request:
            self._stop()
        else:
            self._send()

    def _send(self) -> None:
        if self._is_server or self._active_request or self._pending_transfer:
            return
        text = self.chat_input.text().strip()
        if not text and self._image_path is None:
            return
        if not self.session.ready:
            self.notify.emit("设备还未就绪，请先连接核心板")
            return
        model = self.model_combo.currentText().strip()
        if not model:
            self.notify.emit("请先选择一个模型")
            return
        if not text:
            text = "请描述这张图片。"
        if self._image_path is not None:
            self._start_image_transfer(text)
            return
        self._send_llm(text)

    def _send_llm(self, text: str, *, image_name: str = "", user_added: bool = False) -> None:
        llm = self.session.config.llm()
        messages = [{"role": "system", "content": str(llm.get("system_prompt", ""))}]
        messages.extend(self._history[-20:])
        if not user_added:
            messages.append({"role": "user", "content": text})
        payload = {
            "model": self.model_combo.currentText().strip(),
            "messages": messages,
            "temperature": float(llm.get("temperature", 0.7)),
            "max_tokens": int(self._server_info.get("max_tokens") or llm.get("max_tokens", 1024)),
        }
        if image_name:
            payload["image_name"] = image_name
        try:
            request_id = self.session.send_llm_request(payload)
        except ValueError as exc:
            self.notify.emit(str(exc))
            self.state_hint.setText("请求过长，请清理对话或缩短提示词")
            return
        self._active_request = request_id
        self._wait_timer.start(20000)
        if not user_added:
            self._add_user(text)
        bubble = self._ensure_assistant(request_id)
        bubble.status.setText("请求已发出，等待对端模型 …")
        self.chat_input.clear()
        self._set_send_button("停止", "danger")
        self.state_hint.setText("正在等待对端响应 …")
        self._scroll_bottom()

    def _set_send_button(self, text: str, role: str) -> None:
        self.send_button.setText(text)
        self.send_button.setProperty("role", role)
        self.send_button.style().unpolish(self.send_button)
        self.send_button.style().polish(self.send_button)

    # ------------------------------------------------------------------- image
    def _pick_image(self) -> None:
        if self._is_server or self._pending_transfer:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择要发送的图片",
            "",
            "图片 (*.png *.jpg *.jpeg *.webp *.bmp);;所有文件 (*.*)",
        )
        if not path:
            return
        try:
            prepared = self._prepare_image(path)
        except Exception as exc:  # noqa: BLE001 - user file boundary
            self.notify.emit(f"无法读取图片：{exc}")
            return
        self._delete_image_temp()
        self._image_path = prepared
        pixmap = QPixmap(str(prepared))
        if not pixmap.isNull():
            self.image_thumb.setPixmap(
                pixmap.scaled(58, 44, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            )
        size_kb = prepared.stat().st_size / 1024
        self.image_name.setText(f"{Path(path).name} · {size_kb:.0f} KB")
        self.image_bar.show()
        self.notify.emit("图片已压缩，发送时会先通过 ESP32 传到服务端")

    def _prepare_image(self, source: str) -> Path:
        reader = QImageReader(source)
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            raise ValueError(reader.errorString() or "不支持的图片格式")
        if image.width() > 768 or image.height() > 768:
            image = image.scaled(768, 768, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if image.hasAlphaChannel():
            canvas = QImage(image.size(), QImage.Format_RGB32)
            canvas.fill(Qt.white)
            painter = QPainter(canvas)
            painter.drawImage(0, 0, image)
            painter.end()
            image = canvas
        out_dir = self.session.config.directory / "vision"
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"vision-{uuid4().hex}.jpg"
        if not image.save(str(target), "JPEG", 72):
            raise ValueError("图片压缩保存失败")
        return target

    def _delete_image_temp(self) -> None:
        if self._image_path is not None:
            try:
                self._image_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._image_path = None

    def _clear_image(self) -> None:
        if self._pending_transfer:
            return
        self._delete_image_temp()
        self.image_bar.hide()
        self.image_thumb.clear()
        self.image_name.clear()

    def _start_image_transfer(self, text: str) -> None:
        if self._image_path is None:
            return
        path = self._image_path
        transfer_id = self.session.transfer.start_send(path)
        if not transfer_id:
            self.notify.emit("图片发送失败：文件无法读取或超过大小限制")
            return
        self._pending_transfer = transfer_id
        self._pending_prompt = text
        self._last_user_bubble = self._add_user(text, image_path=path)
        self.chat_input.clear()
        self._set_send_button("取消", "danger")
        self.attach_button.setEnabled(False)
        self.state_hint.setText("正在把图片传到对端，完成后自动提问 …")

    def _on_image_progress(self, payload: dict) -> None:
        if str(payload.get("transfer_id", "")) != self._pending_transfer:
            return
        percent = payload.get("percent")
        if isinstance(percent, (int, float)):
            self.state_hint.setText(f"正在发送图片 {percent:.0f}% …")
        else:
            self.state_hint.setText("正在发送图片 …")

    def _on_image_sent(self, payload: dict) -> None:
        if str(payload.get("transfer_id", "")) != self._pending_transfer:
            return
        name = str(payload.get("name") or "")
        prompt = self._pending_prompt or "请描述这张图片。"
        self._pending_transfer = ""
        self._pending_prompt = ""
        self.attach_button.setEnabled(True)
        self._delete_image_temp()
        self.image_bar.hide()
        if not name:
            self._finish_request()
            self.notify.emit("图片已发送，但没有拿到文件名")
            return
        self._send_llm(prompt, image_name=name, user_added=True)

    def _on_image_failed(self, payload: dict) -> None:
        if str(payload.get("transfer_id", "")) != self._pending_transfer:
            return
        self._cancel_image_transfer(str(payload.get("error") or "图片发送失败"))

    def _cancel_image_transfer(self, message: str) -> None:
        if self._pending_transfer:
            self.session.transfer.cancel_send(self._pending_transfer)
        self._pending_transfer = ""
        self._pending_prompt = ""
        self.attach_button.setEnabled(True)
        self._delete_image_temp()
        self.image_bar.hide()
        if self._last_user_bubble is not None:
            self._last_user_bubble.set_status(message, "danger")
        self._finish_request()
        self.notify.emit(message)

    def _stop(self) -> None:
        if not self._active_request:
            return
        self.session.cancel_llm(self._active_request)
        bubble = self._assistant.get(self._active_request)
        if bubble:
            bubble.status.setText("已停止生成")
        self._finish_request()
        self.notify.emit("已请求停止生成")

    def _on_wait_timeout(self) -> None:
        if not self._active_request:
            return
        request_id = self._active_request
        self.session.cancel_llm(request_id)
        bubble = self._assistant.get(request_id)
        if bubble:
            bubble.status.setText("等待超时：服务端没有开始回复")
            bubble.status.setStyleSheet(f"color: {COLORS['danger']}; font-size: 8pt;")
        self.notify.emit(
            "等待服务端响应超时。请确认对端已切换为“服务端”角色、模型服务已启动，"
            "并查看对端日志中的 LLM request。"
        )
        self._finish_request()

    def _finish_request(self) -> None:
        self._wait_timer.stop()
        self._active_request = ""
        self.attach_button.setEnabled(not self._is_server)
        if self._is_server:
            self.send_button.setEnabled(False)
            self._set_send_button("等待", "primary")
        else:
            self.send_button.setEnabled(True)
            self._set_send_button("发送", "primary")
        self.state_hint.setText("可以继续提问")

    def _add_user(self, text: str, *, image_path: Path | None = None) -> ChatBubble:
        self.empty.hide()
        bubble = ChatBubble(
            text,
            mine=True,
            nickname="我",
            timestamp=time.strftime("%H:%M"),
            color=COLORS["coral"],
            image_path=str(image_path) if image_path else "",
        )
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, bubble)
        self._history.append({"role": "user", "content": text + ("（图片）" if image_path else "")})
        self._scroll_bottom()
        return bubble

    def _ensure_assistant(self, request_id: str) -> MarkdownBubble:
        self.empty.hide()
        bubble = self._assistant.get(request_id)
        if bubble is None:
            bubble = MarkdownBubble()
            self._assistant[request_id] = bubble
            self.chat_layout.insertWidget(self.chat_layout.count() - 1, bubble)
            self._scroll_bottom()
        return bubble

    def _on_request_seen(self, payload: dict) -> None:
        if not self._is_server:
            return
        self._server_requests += 1
        self.requests_value.setText(f"本次会话请求：{self._server_requests}")
        request_id = str(payload.get("request_id", ""))
        messages = payload.get("messages") or []
        prompt = ""
        has_image = bool(payload.get("image_name") or payload.get("image_path"))
        for item in reversed(messages):
            if isinstance(item, dict) and item.get("role") == "user":
                prompt = _content_text(item.get("content"))
                content = item.get("content")
                if isinstance(content, list):
                    has_image = has_image or any(
                        isinstance(part, dict) and part.get("type") == "image_url"
                        for part in content
                    )
                break
        if has_image:
            prompt = f"🖼 {prompt or '（图片）'}"
        if prompt and request_id not in self._request_bubbles:
            self.empty.hide()
            bubble = ChatBubble(
                prompt, mine=False, nickname="远端用户", timestamp=time.strftime("%H:%M"), color=COLORS["teal"]
            )
            self._request_bubbles[request_id] = bubble
            self.chat_layout.insertWidget(self.chat_layout.count() - 1, bubble)
            self._scroll_bottom()

    def _on_started(self, request_id: str) -> None:
        if not self._is_server and self._active_request and request_id != self._active_request:
            return
        if self._is_server:
            bubble = self._ensure_assistant(request_id)
            bubble.status.setText("正在生成…")
        elif request_id == self._active_request:
            self._wait_timer.stop()
            self._assistant.setdefault(request_id, self._ensure_assistant(request_id))
            self._assistant[request_id].status.setText("模型正在生成…")

    def _on_delta(self, request_id: str, text: str, part: int) -> None:
        bubble = self._ensure_assistant(request_id)
        bubble.append(text)
        if part == 0:
            bubble.status.setText("正在生成…")

    def _on_done(self, request_id: str, info: dict) -> None:
        bubble = self._assistant.get(request_id)
        if bubble:
            content = bubble.view.document().toMarkdown()
            bubble.set_markdown(content, done=True)
            usage = info.get("usage") or {}
            tokens = usage.get("completion_tokens") or usage.get("total_tokens")
            bubble.status.setText(f"完成 · {tokens} tokens" if tokens else "完成")
            if not self._is_server:
                self._history.append({"role": "assistant", "content": content})
        if request_id == self._active_request:
            self._finish_request()
        self._scroll_bottom()

    def _on_error(self, request_id: str, message: str) -> None:
        if request_id == "models":
            self.notify.emit(message)
            return
        bubble = self._assistant.get(request_id) or self._ensure_assistant(request_id)
        bubble.status.setText(f"出错：{message}")
        bubble.status.setStyleSheet(f"color: {COLORS['danger']}; font-size: 8pt;")
        if request_id == self._active_request:
            self._finish_request()
        self.notify.emit(message)

    def _clear_chat(self) -> None:
        while self.chat_layout.count():
            item = self.chat_layout.takeAt(0)
            widget = item.widget()
            if widget is not None and widget is not self.empty:
                widget.setParent(None)
        self.chat_layout.addWidget(self.empty)
        self.chat_layout.addStretch(1)
        self._assistant.clear()
        self._request_bubbles.clear()
        self._history.clear()
        self._last_user_bubble = None
        self._clear_image()
        self.empty.show()

    def _scroll_bottom(self) -> None:
        bar = self.scroll.verticalScrollBar()
        from PyQt5.QtCore import QTimer

        QTimer.singleShot(20, lambda: bar.setValue(bar.maximum()))

    # ------------------------------------------------------------------ status
    def _on_ready(self, ready: bool) -> None:
        if ready:
            self.link_pill.set_status("设备就绪", "success")
            self.ready_value.setText("核心板已连接，等待无线配对")
            self.refresh_settings()
        else:
            self.link_pill.set_status("等待设备", "neutral")
            self.ready_value.setText("等待连接")

    def _on_presence(self, info: dict) -> None:
        name = str(info.get("nickname") or "对端")
        self.peer_value.setText(f"对端：{name}")
        self.link_pill.set_status("无线链路正常", "success")
        if not self._is_server and str(info.get("llm_role") or "") == "server":
            self._on_model_info(
                {
                    "model": info.get("llm_model", ""),
                    "max_tokens": info.get("llm_max_tokens", 0),
                    "timeout_sec": info.get("llm_timeout_sec", 0),
                }
            )

    def _on_link(self, info: dict) -> None:
        paired = bool(info.get("paired"))
        online = bool(info.get("online"))
        if paired and online:
            self.link_pill.set_status("已配对", "success")
        elif paired:
            self.link_pill.set_status("已配对 · 离线", "warm")
        else:
            self.link_pill.set_status("等待配对", "neutral")
        rssi = info.get("rssi")
        if rssi:
            self.rssi_value.setText(f"RSSI：{rssi} dBm")

    def _on_server_activity(self, message: str, request_id: str) -> None:
        if self._is_server:
            self.state_hint.setText(message)
