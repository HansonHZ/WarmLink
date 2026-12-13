from __future__ import annotations

import threading
from pathlib import Path

from PyQt5.QtCore import Qt, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..components import Card, IconBadge, NoWheelComboBox, SectionHeader
from ..i18n import EN, ZH, apply_language, manager as language_manager, port_label, t
from ..theme import COLORS
from ...core.config import APP_VERSION
from ...core.llm import model_names
from ...core.serial_link import scan_ports
from ...core.session import SessionController

DEFAULT_PROMPT_ZH = "你是 WarmLink 无线大模型助手，回答简洁、准确，并使用用户的语言。"
DEFAULT_PROMPT_EN = (
    "You are the WarmLink wireless LLM assistant. Answer concisely and accurately, "
    "and reply in the user's language."
)


class SettingsPage(QWidget):
    notify = pyqtSignal(str)
    saved = pyqtSignal(dict)
    open_docs = pyqtSignal()
    open_about = pyqtSignal()
    models_loaded = pyqtSignal(object)
    models_failed = pyqtSignal(str)
    title = "设置"

    def __init__(self, session: SessionController, parent=None) -> None:
        super().__init__(parent)
        self.session = session
        self._fetching_models = False
        self._build()
        self.models_loaded.connect(self._on_models_loaded)
        self.models_failed.connect(self._on_models_failed)
        self.load()
        self.retranslate()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(14)
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        heading = QLabel("设置")
        heading.setObjectName("H1")
        sub = QLabel("连接、配对、模型与接收目录 · 修改后点击保存并应用")
        sub.setObjectName("Sub")
        title_box.addWidget(heading)
        title_box.addWidget(sub)
        header.addLayout(title_box, 1)
        self.language_combo = NoWheelComboBox()
        self.language_combo.setFixedWidth(126)
        self.language_combo.addItem("简体中文", ZH)
        self.language_combo.addItem("English", EN)
        index = self.language_combo.findData(language_manager.language)
        self.language_combo.setCurrentIndex(max(0, index))
        self.language_combo.currentIndexChanged.connect(self._language_changed)
        header.addWidget(self.language_combo)
        self.save_button = QPushButton("保存并应用")
        self.save_button.setProperty("role", "primary")
        self.save_button.setMinimumWidth(132)
        self.save_button.clicked.connect(self._save)
        header.addWidget(self.save_button)
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        columns = QHBoxLayout(content)
        columns.setContentsMargins(0, 0, 4, 0)
        columns.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(14)
        right = QVBoxLayout()
        right.setSpacing(14)
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)

        left.addWidget(self._connection_card())
        left.addWidget(self._pairing_card())
        left.addWidget(self._transfer_card())
        left.addStretch(1)

        right.addWidget(self._llm_card())
        right.addWidget(self._about_card())
        right.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll, 1)

    def _connection_card(self) -> Card:
        card = Card(margins=(20, 16, 20, 18), spacing=12)
        card.add(SectionHeader("设备连接", "选择端口与波特率"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        port_row = QHBoxLayout()
        self.port_combo = NoWheelComboBox()
        self.port_combo.setMinimumWidth(240)
        refresh = QPushButton("刷新")
        refresh.setProperty("role", "secondary")
        refresh.setFixedHeight(32)
        refresh.clicked.connect(self.scan)
        port_row.addWidget(self.port_combo, 1)
        port_row.addWidget(refresh)
        form.addRow("串口", port_row)
        self.baud_combo = NoWheelComboBox()
        self.baud_combo.setEditable(True)
        for baud in (921600, 460800, 230400, 115200):
            self.baud_combo.addItem(str(baud))
        form.addRow("波特率", self.baud_combo)
        self.nickname_edit = QLineEdit()
        self.nickname_edit.setPlaceholderText("例如：书房电脑")
        form.addRow("本机昵称", self.nickname_edit)
        self.usb_hint = QLabel(
            "提示：USB 透传需使用核心板原生 USB 口，并在 Arduino IDE 中设置 "
            "USB CDC On Boot = Enabled。"
        )
        self.usb_hint.setObjectName("Tiny")
        self.usb_hint.setWordWrap(True)
        card.body.addLayout(form)
        card.body.addWidget(self.usb_hint)
        return card

    def _pairing_card(self) -> Card:
        card = Card(margins=(20, 16, 20, 18), spacing=12)
        card.add(SectionHeader("无线配对", "两块核心板必须一致"))
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        self.pair_edit = QLineEdit()
        self.pair_edit.setPlaceholderText("WARM-LINK")
        self.pair_edit.setMaxLength(32)
        form.addRow("配对码", self.pair_edit)
        self.channel_spin = QSpinBox()
        self.channel_spin.setRange(1, 13)
        self.channel_spin.setSuffix(" 信道")
        form.addRow("无线信道", self.channel_spin)
        card.body.addLayout(form)
        note = QLabel(
            "配对码用于生成 ESP-NOW 的链路标识，不同配对码互不串台。"
            "修改后请确保两块板都应用了同样的值。"
        )
        note.setObjectName("Tiny")
        note.setWordWrap(True)
        card.body.addWidget(note)
        clear = QPushButton("清除当前配对")
        clear.setProperty("role", "ghost")
        clear.clicked.connect(self._clear_pairing)
        card.body.addWidget(clear)
        return card

    def _transfer_card(self) -> Card:
        card = Card(margins=(20, 16, 20, 18), spacing=12)
        card.add(SectionHeader("文件与接收", "落盘位置"))
        row = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self.dir_edit.setReadOnly(True)
        choose = QPushButton("更改")
        choose.setProperty("role", "secondary")
        choose.clicked.connect(self._choose_dir)
        row.addWidget(self.dir_edit, 1)
        row.addWidget(choose)
        card.body.addLayout(row)
        self.auto_open = QCheckBox("接收完成后自动打开所在文件夹")
        self.auto_open.setObjectName("Check")
        card.body.addWidget(self.auto_open)
        self.keep_awake = QCheckBox("传输期间阻止电脑休眠")
        self.keep_awake.setObjectName("Check")
        self.keep_awake.setChecked(True)
        card.body.addWidget(self.keep_awake)
        return card

    def _llm_card(self) -> Card:
        card = Card(margins=(20, 16, 20, 18), spacing=12)
        card.add(SectionHeader("无线大模型", "OpenAI 兼容接口"))
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        self.role_combo = NoWheelComboBox()
        self.role_combo.addItem("服务端：本机提供模型", "server")
        self.role_combo.addItem("客户端：调用对端模型", "client")
        self.role_combo.currentIndexChanged.connect(self._role_changed)
        form.addRow("本机角色", self.role_combo)
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("http://127.0.0.1:1234/v1")
        form.addRow("服务地址", self.base_url_edit)
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText("可选，LM Studio 通常留空")
        form.addRow("API Key", self.api_key_edit)
        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        self.model_combo = NoWheelComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setMinimumWidth(180)
        self.model_combo.setPlaceholderText("例如 qwen2.5-vl-7b")
        model_row.addWidget(self.model_combo, 1)
        self.fetch_models_button = QPushButton("获取列表")
        self.fetch_models_button.setProperty("role", "secondary")
        self.fetch_models_button.setFixedHeight(32)
        self.fetch_models_button.clicked.connect(self._fetch_models)
        model_row.addWidget(self.fetch_models_button)
        form.addRow("默认模型", model_row)
        temp_row = QHBoxLayout()
        self.temp_spin = QDoubleSpinBox()
        self.temp_spin.setRange(0.0, 2.0)
        self.temp_spin.setSingleStep(0.1)
        self.temp_spin.setDecimals(1)
        self.tokens_spin = QSpinBox()
        self.tokens_spin.setRange(64, 131072)
        self.tokens_spin.setSingleStep(256)
        self.tokens_spin.setSuffix(" tokens")
        self.tokens_spin.setMinimumWidth(104)
        self.tokens_spin.setToolTip(
            "服务端单次回复的输出上限，按当前加载的模型能力设置；"
            "上下文窗口本身由 LM Studio / Ollama 加载模型时决定。"
        )
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(10, 1800)
        self.timeout_spin.setSingleStep(30)
        self.timeout_spin.setSuffix(" 秒")
        self.timeout_spin.setToolTip("服务端等待模型返回的最长时间；长回答或本地慢模型可调大。")
        for spin in (self.channel_spin, self.temp_spin, self.tokens_spin, self.timeout_spin):
            spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        temp_row.addWidget(self.temp_spin)
        temp_row.addStretch(1)
        form.addRow("温度", temp_row)
        token_row = QHBoxLayout()
        token_row.setSpacing(5)
        token_row.addWidget(self.tokens_spin)
        self.token_presets = QWidget()
        preset_layout = QHBoxLayout(self.token_presets)
        preset_layout.setContentsMargins(0, 0, 0, 0)
        preset_layout.setSpacing(3)
        for value in (1024, 2048, 4096, 8192, 16384, 32768):
            preset = QPushButton(f"{value // 1024}K" if value >= 1024 else str(value))
            preset.setObjectName("TokenPreset")
            preset.setCursor(Qt.PointingHandCursor)
            preset.setFixedHeight(24)
            preset.clicked.connect(lambda _checked=False, v=value: self.tokens_spin.setValue(v))
            preset_layout.addWidget(preset)
        token_row.addWidget(self.token_presets)
        token_row.addStretch(1)
        form.addRow("回复上限", token_row)
        form.addRow("回复超时", self.timeout_spin)
        self.system_edit = QPlainTextEdit()
        self.system_edit.setFixedHeight(76)
        self.system_edit.setPlaceholderText("系统提示词")
        form.addRow("系统提示", self.system_edit)
        card.body.addLayout(form)
        self.llm_hint = QLabel("")
        self.llm_hint.setObjectName("Tiny")
        self.llm_hint.setWordWrap(True)
        card.body.addWidget(self.llm_hint)
        self.base_url_edit.editingFinished.connect(self._fetch_models_if_empty)
        self.test_button = QPushButton("测试本地模型服务")
        self.test_button.setProperty("role", "secondary")
        self.test_button.clicked.connect(self._test_llm)
        card.body.addWidget(self.test_button)
        return card

    def _about_card(self) -> Card:
        card = Card(soft=True, margins=(20, 16, 20, 18), spacing=10)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(IconBadge("chat", COLORS["coral"], 38))
        text = QVBoxLayout()
        text.setSpacing(1)
        name = QLabel("WarmLink 暖联")
        name.setObjectName("Strong")
        self.version_label = QLabel(f"版本 {APP_VERSION} · ESP32-S3 无线透传")
        self.version_label.setObjectName("Tiny")
        text.addWidget(name)
        text.addWidget(self.version_label)
        head.addLayout(text, 1)
        card.body.addLayout(head)
        intro = QLabel(
            "两枚 ESP32-S3 通过 ESP-NOW 直连，为两台电脑提供串口、USB 与大模型三条通道。"
            "所有数据只在两块核心板之间飞行。"
        )
        intro.setObjectName("Body")
        intro.setWordWrap(True)
        self.intro_label = intro
        card.body.addWidget(intro)
        docs = QPushButton("打开使用说明")
        docs.setProperty("role", "ghost")
        docs.clicked.connect(self.open_docs)
        card.body.addWidget(docs)
        about = QPushButton("关于软件")
        about.setProperty("role", "ghost")
        about.clicked.connect(self.open_about)
        card.body.addWidget(about)
        protocol = QLabel("协议 v1 · 1 KiB 帧 · CRC16 · SHA-256 文件校验")
        protocol.setObjectName("Tiny")
        protocol.setWordWrap(True)
        card.body.addWidget(protocol)
        return card

    # -------------------------------------------------------------------- data
    def load(self) -> None:
        c = self.session.config
        self.scan(select=str(c.get("port", "")))
        index = self.baud_combo.findText(str(c.get("baud", 921600)))
        if index >= 0:
            self.baud_combo.setCurrentIndex(index)
        else:
            self.baud_combo.setCurrentText(str(c.get("baud", 921600)))
        self.nickname_edit.setText(str(c.get("nickname", "")))
        self.pair_edit.setText(str(c.get("pair_code", "WARM-LINK")))
        self.channel_spin.setValue(int(c.get("channel", 6)))
        self.dir_edit.setText(str(c.get("receive_dir", "")))
        llm = c.llm()
        role_index = self.role_combo.findData(str(llm.get("role", "server")))
        self.role_combo.blockSignals(True)
        self.role_combo.setCurrentIndex(max(0, role_index))
        self.role_combo.blockSignals(False)
        self.base_url_edit.setText(str(llm.get("base_url", "")))
        self.api_key_edit.setText(str(llm.get("api_key", "")))
        model = str(llm.get("model", "")).strip()
        self.model_combo.clear()
        if model:
            self.model_combo.addItem(model)
            self.model_combo.setCurrentText(model)
        else:
            self.model_combo.setCurrentText("")
        self.temp_spin.setValue(float(llm.get("temperature", 0.7)))
        self.tokens_spin.setValue(int(llm.get("max_tokens", 1024)))
        self.timeout_spin.setValue(int(llm.get("timeout_sec", 300)))
        self.system_edit.setPlainText(str(llm.get("system_prompt", "")))
        self._role_changed()

    def scan(self, select: str | None = None) -> None:
        current = select if select is not None else self.port_combo.currentData()
        self.port_combo.clear()
        self.port_combo.addItem(t("未选择 · 请选择串口"), "")
        for port in scan_ports():
            self.port_combo.addItem(port_label(port.label), port.device)
        index = self.port_combo.findData(current or "")
        if index >= 0:
            self.port_combo.setCurrentIndex(index)

    def _language_changed(self) -> None:
        code = str(self.language_combo.currentData() or ZH)
        language_manager.set_language(code, self.session.config)

    def reload_language(self) -> None:
        self.language_combo.blockSignals(True)
        index = self.language_combo.findData(language_manager.language)
        self.language_combo.setCurrentIndex(max(0, index))
        self.language_combo.blockSignals(False)
        self.retranslate()

    def retranslate(self) -> None:
        apply_language(self)
        server_items = ["服务端：本机提供模型", "客户端：调用对端模型"]
        for i in range(self.role_combo.count()):
            data = str(self.role_combo.itemData(i) or "")
            if data == "server":
                self.role_combo.setItemText(i, t(server_items[0]))
            elif data == "client":
                self.role_combo.setItemText(i, t(server_items[1]))
        for i in range(self.port_combo.count()):
            if not self.port_combo.itemData(i):
                self.port_combo.setItemText(i, t("未选择 · 请选择串口"))
        self.version_label.setText(
            f"{t('版本')} {APP_VERSION} · {t('ESP32-S3 无线透传工作台')}"
        )
        self.intro_label.setText(
            t(
                "两枚 ESP32-S3 通过 ESP-NOW 直连，为两台电脑提供串口、USB 与大模型三条通道。"
                "所有数据只在两块核心板之间飞行。"
            )
        )
        self.channel_spin.setSuffix(t(" 信道"))
        self.timeout_spin.setSuffix(t(" 秒"))
        current_prompt = self.system_edit.toPlainText().strip()
        if current_prompt in (DEFAULT_PROMPT_ZH, DEFAULT_PROMPT_EN):
            self.system_edit.setPlainText(
                DEFAULT_PROMPT_EN if language_manager.language == EN else DEFAULT_PROMPT_ZH
            )
        self._role_changed()

    def _role_changed(self) -> None:
        server = self.role_combo.currentData() == "server"
        self.base_url_edit.setEnabled(server)
        self.api_key_edit.setEnabled(server)
        # Reply limit and timeout are enforced by the service host.
        self.tokens_spin.setEnabled(server)
        self.timeout_spin.setEnabled(server)
        if server:
            self.tokens_spin.setSpecialValueText("")
            self.tokens_spin.setRange(0, 131072)
            if self.tokens_spin.value() <= 0:
                self.tokens_spin.setValue(getattr(self, "_last_server_tokens", 1024))
            self.timeout_spin.setSpecialValueText("")
            self.timeout_spin.setRange(0, 1800)
            if self.timeout_spin.value() <= 0:
                self.timeout_spin.setValue(getattr(self, "_last_server_timeout", 300))
        else:
            # Remember the real values while showing the read-only sentinel.
            if self.tokens_spin.value() >= 64:
                self._last_server_tokens = int(self.tokens_spin.value())
            if self.timeout_spin.value() >= 10:
                self._last_server_timeout = int(self.timeout_spin.value())
            self.tokens_spin.setRange(0, 0)
            self.tokens_spin.setSpecialValueText(t("由服务端决定"))
            self.timeout_spin.setRange(0, 0)
            self.timeout_spin.setSpecialValueText(t("由服务端决定"))
        self.tokens_spin.setToolTip(
            t("由服务端设置；客户端会同步显示服务端实际使用的上限。")
            if not server
            else t("服务端单次回复的输出上限；上下文窗口由模型加载时决定。")
        )
        self.timeout_spin.setToolTip(
            t("由服务端设置；客户端只负责等待结果。")
            if not server
            else t("服务端等待模型返回的最长时间。")
        )
        self.llm_hint.setText(
            t(
                "服务端模式：填好服务地址后点「获取列表」选择模型；Ollama / LM Studio 均可。"
                "「回复上限」是单次输出，保存后自动同步到客户端；上下文窗口由加载模型时决定。"
            )
            if server
            else t("客户端模式：服务地址、模型、回复上限与超时均由对端同步；本机只需连接核心板。")
        )
        self.fetch_models_button.setEnabled(server)
        self.token_presets.setVisible(server)
        self.test_button.setEnabled(server)
        self.test_button.setText(
            t("测试本地模型服务") if server else t("客户端模式 · 由对端提供服务")
        )
        self.test_button.setToolTip(
            "" if server else t("客户端模式由对端提供服务，无需在本机测试")
        )

    def _fetch_models_if_empty(self) -> None:
        if not self._fetching_models and self.model_combo.count() == 0:
            self._fetch_models()

    def _fetch_models(self) -> None:
        if self._fetching_models:
            return
        if self.role_combo.currentData() != "server":
            self.notify.emit("客户端模式请在聊天页向对端获取模型列表")
            return
        base = self.base_url_edit.text().strip() or "http://127.0.0.1:1234/v1"
        key = self.api_key_edit.text().strip()
        self._fetching_models = True
        self.fetch_models_button.setEnabled(False)
        self.fetch_models_button.setText("获取中 …")
        self.notify.emit("正在连接模型服务，获取模型列表 …")

        def work() -> None:
            try:
                names = model_names(base, key)
            except Exception as exc:  # noqa: BLE001 - worker thread boundary
                self.models_failed.emit(f"获取模型列表失败：{exc}")
            else:
                self.models_loaded.emit(names)

        threading.Thread(target=work, name="warmlink-settings-models", daemon=True).start()

    def _on_models_loaded(self, models: list) -> None:
        self._fetching_models = False
        self.fetch_models_button.setEnabled(self.role_combo.currentData() == "server")
        self.fetch_models_button.setText("获取列表")
        names = [str(name) for name in (models or []) if str(name).strip()]
        if not names:
            self.notify.emit("服务已连接，但没有返回模型；请先在 LM Studio / Ollama 加载模型")
            return
        current = self.model_combo.currentText().strip()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        self.model_combo.addItems(names)
        if current:
            self.model_combo.setCurrentText(current)
        else:
            self.model_combo.setCurrentIndex(0)
        self.model_combo.blockSignals(False)
        self.notify.emit(f"已获取 {len(names)} 个模型，可在「默认模型」下拉框选择")

    def _on_models_failed(self, message: str) -> None:
        self._fetching_models = False
        self.fetch_models_button.setEnabled(self.role_combo.currentData() == "server")
        self.fetch_models_button.setText("获取列表")
        self.notify.emit(message)

    def _choose_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "选择接收目录", self.dir_edit.text())
        if directory:
            self.dir_edit.setText(directory)

    def _clear_pairing(self) -> None:
        self.session.clear_pairing()

    def _test_llm(self) -> None:
        self.session.llm.configure(self.session.config.llm())
        self.session.llm.fetch_models()
        self.session.llm.models_ready.connect(self._on_test_ok)
        self.session.llm.models_error.connect(self._on_test_error)
        self.notify.emit("正在连接本地模型服务 …")

    def _on_test_ok(self, models: list) -> None:
        try:
            self.session.llm.models_ready.disconnect(self._on_test_ok)
            self.session.llm.models_error.disconnect(self._on_test_error)
        except TypeError:
            pass
        self.notify.emit(f"本地服务可用，共 {len(models)} 个模型")

    def _on_test_error(self, message: str) -> None:
        try:
            self.session.llm.models_ready.disconnect(self._on_test_ok)
            self.session.llm.models_error.disconnect(self._on_test_error)
        except TypeError:
            pass
        self.notify.emit(message)

    def _save(self) -> None:
        old_port = str(self.session.config.get("port", ""))
        pair = self.pair_edit.text().strip()
        if len(pair) < 4:
            self.notify.emit("配对码至少 4 个字符")
            return
        port = str(self.port_combo.currentData() or "")
        baud_text = self.baud_combo.currentText().strip()
        try:
            baud = int(baud_text)
        except ValueError:
            self.notify.emit("波特率必须是整数")
            return
        if baud < 9600:
            self.notify.emit("波特率过低，建议使用 921600")
            return
        is_server = self.role_combo.currentData() == "server"
        old_llm = dict(self.session.config.llm())
        llm = {
            "role": self.role_combo.currentData(),
            "base_url": self.base_url_edit.text().strip() or "http://127.0.0.1:1234/v1",
            "api_key": self.api_key_edit.text().strip(),
            "model": self.model_combo.currentText().strip(),
            "temperature": round(float(self.temp_spin.value()), 2),
            # In client mode these are rendered as "由服务端决定"; keep the
            # last valid server values instead of persisting the sentinel zero.
            "max_tokens": max(64, int(self.tokens_spin.value()))
            if is_server
            else int(old_llm.get("max_tokens", 1024)),
            "timeout_sec": max(10, int(self.timeout_spin.value()))
            if is_server
            else int(old_llm.get("timeout_sec", 300)),
            "system_prompt": self.system_edit.toPlainText().strip(),
        }
        values = {
            "port": port,
            "previous_port": old_port,
            "baud": baud,
            "nickname": self.nickname_edit.text().strip(),
            "pair_code": pair,
            "channel": int(self.channel_spin.value()),
            "receive_dir": self.dir_edit.text().strip(),
            "llm": llm,
            "llm_changed": old_llm != llm,
        }
        c = self.session.config
        for key, value in values.items():
            if key != "llm":
                c.set(key, value, save=False)
        c.apply_llm(llm)
        c.save()
        self.session.transfer.set_receive_dir(values["receive_dir"])
        self.session.llm.configure(llm)
        self.session.apply_pairing(pair, values["channel"])
        self.saved.emit(values)
        self.notify.emit("设置已保存并应用")
