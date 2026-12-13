from __future__ import annotations

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QWidget,
)

ZH = "zh"
EN = "en"
LANGUAGES = {ZH: "简体中文", EN: "English"}

# Source strings are Simplified Chinese.  Keys are intentionally exact so the
# widget walker can translate existing pages without a rebuild.
EN_TEXT: dict[str, str] = {
    # Shell
    "WarmLink 暖联": "WarmLink",
    "ESP32-S3 无线透传工作台": "ESP32-S3 Wireless Bridge Workbench",
    "工作台": "Workspace",
    "工 作 模 式": "MODES",
    "系 统": "SYSTEM",
    "串口透传": "UART Bridge",
    "USB 透传": "USB Bridge",
    "无线大模型": "Wireless LLM",
    "设置": "Settings",
    "设置与关于": "Settings & About",
    "聊天 · 调试 · 刷机 · 文件": "Chat · Debug · Flash · Files",
    "原生 USB 数据通道": "Native USB data channel",
    "跨网络调用本地模型": "Call a local model across networks",
    "连接 · 配对 · 模型 · 版本": "Link · Pair · Model",
    "选择端口后开始透传 · 当前：串口透传": "Choose a port to start · UART bridge",
    "选择端口后开始透传 · 当前：USB 透传": "Choose a port to start · USB bridge",
    "跨网络调用本地模型 · 当前：无线大模型": "Local model across networks · Wireless LLM",
    "连接、配对、模型与接收目录 · 当前：设置": "Link, pairing, model and downloads · Settings",
    "当前配对": "CURRENT PAIR",
    "设备状态": "DEVICE STATUS",
    "尚未连接核心板": "No board connected",
    "使用说明": "User guide",
    "使用说明  →": "User guide  →",
    "关于": "About",
    "关于软件": "About WarmLink",
    "连接": "Connect",
    "断开": "Disconnect",
    "未连接": "Not connected",
    "设备就绪": "Device ready",
    "等待设备": "Waiting for device",
    "等待配对": "Waiting for peer",
    "已配对 · 在线": "Paired · Online",
    "已配对 · 离线": "Paired · Offline",
    "连接失败": "Connection failed",
    "连接中": "Connecting",
    "固件 —": "Firmware —",
    "固件 {version}": "Firmware {version}",
    "固件 已握手": "Firmware handshake OK",
    "ESP32-S3 已就绪": "ESP32-S3 is ready",
    " 信道": " ch",
    " 秒": " s",
    "未选择 · 请选择串口": "Not selected · choose a port",
    "信道 {channel} · ESP-NOW 点对点": "Channel {channel} · ESP-NOW peer-to-peer",
    "端口已变更，正在重新连接 …": "Port changed · reconnecting …",
    "USB 透传请选择标有原生 USB 的端口，并确认固件已开启 USB CDC": "For USB bridge, select the native USB port and enable USB CDC in firmware.",
    "就绪 · 请选择串口并连接": "Ready · select a port and connect",
    "ESP-NOW · 端到端": "ESP-NOW · End to end",
    "没有发现串口设备 · 点击 ⟳ 重试": "No serial port found · click ⟳ to rescan",
    "选择连接本机的 ESP32-S3 对应串口": "Select the serial port of the local ESP32-S3",
    "重新扫描串口": "Rescan serial ports",
    "简体中文": "简体中文",
    "界面语言": "Language",
    # Pages / shared
    "聊天": "Chat",
    "终端": "Terminal",
    "文件": "Files",
    "发送": "Send",
    "停止": "Stop",
    "取消": "Cancel",
    "移除": "Remove",
    "刷新": "Refresh",
    "清空": "Clear",
    "保存并应用": "Save & Apply",
    "打开使用说明": "Open user guide",
    "打开接收目录": "Open download folder",
    "更改接收目录": "Change download folder",
    "选择文件": "Choose file",
    "传输记录": "TRANSFERS",
    "接收设置": "RECEIVE",
    "文件落盘位置": "Download location",
    "无线文件传输": "Wireless file transfer",
    "512 B 分片 · 滑窗重传 · SHA-256 校验": "512 B chunks · sliding window · SHA-256",
    "把文件拖到这里，或点击选择": "Drop a file here, or choose one",
    "支持图片、文档、压缩包等任意文件 · 分片校验后落盘": "Images, documents, archives — verified after transfer",
    "还没有传输记录": "No transfers yet",
    "拖入一个文件，体验无线传输。": "Drop a file to start a wireless transfer.",
    "等待对端 …": "Waiting for peer …",
    "传输中 …": "Transferring …",
    "等待对端上线": "Waiting for peer",
    "对端在线": "Peer online",
    "USB-UART 桥接 · 921600 bps · 聊天 / 调试终端 / 文件": "USB-UART bridge · 921600 bps · Chat / Terminal / Files",
    "ESP32-S3 原生 USB CDC · 纯 USB 数据通道 · 聊天 / 调试终端 / 文件": "Native ESP32-S3 USB CDC · Chat / Terminal / Files",
    "两条核心板": "two boards",
    "服务端": "Server",
    "客户端": "Client",
    "监听地址": "Listening on",
    "服务端待命：另一台电脑发来的对话会实时显示": "Server ready · remote conversations appear here in real time",
    "服务端模式：远端请求会显示在这里，可在设置中切换为客户端": "Server mode: remote requests appear here; switch to Client in Settings",
    "请求将经过核心板转发到对端服务端": "Requests are forwarded through the board to the peer server",
    "准备就绪后即可向对端模型提问": "Ready to ask the remote model",
    "服务端回复上限": "Server reply limit",
    "上下文由模型决定": "context set by the model",
    "回复上限由服务端决定 · 刷新模型列表后同步": "Reply limit set by server · refresh models to sync",
    " 信道": " ch",
    " 秒": " s",
    "等待选择模型": "No model selected",
    "两块 ESP32-S3 使用相同配对码即可自动互联": "Two ESP32-S3 boards pair automatically with the same code",
    "开始一段暖暖的对话": "Start a warm conversation",
    "连好核心板后，在下面输入消息。文字会经过 ESP-NOW 无线链路到达另一台电脑。": "Connect the board, then type below. Messages travel over ESP-NOW to the other computer.",
    "输入消息，Enter 发送，Shift+Enter 换行 …": "Message… Enter to send, Shift+Enter for a new line",
    "聊天内容与文件都经核心板无线转发 · 不经过云端": "Chat and files travel through the boards, never the cloud",
    "链路概览": "LINK OVERVIEW",
    "实时状态": "Live status",
    "接收": "Received",
    "发送": "Sent",
    "延迟": "Latency",
    "选择端口并连接后，这里会显示速率与配对信息。": "Connect a port to see rates and pairing details.",
    "小提示": "TIPS",
    "让连接更稳": "Keep the link stable",
    "关于调试终端": "ABOUT THE TERMINAL",
    "应用层字节流": "Application byte stream",
    "本页统计": "PAGE STATS",
    "自打开应用起": "Since app start",
    "接收设置": "RECEIVE SETTINGS",
    "HEX 发送": "HEX send",
    "自动回车": "Auto newline",
    "原始串口 · 921600 8N1": "Raw serial · 921600 8N1",
    "输入内容，Enter 发送": "Type and press Enter",
    "串口数据会显示在这里。\n\n可以发送文本或 HEX；对端设备看到的是一段原始字节流。": "Serial data appears here.\n\nSend text or HEX; the peer sees a raw byte stream.",
    # Settings
    "连接、配对、模型与接收目录 · 修改后点击保存并应用": "Link, pairing, model and download folder · save to apply",
    "设备连接": "DEVICE LINK",
    "选择端口与波特率": "Port and baud rate",
    "串口": "Serial port",
    "波特率": "Baud rate",
    "本机昵称": "Nickname",
    "例如：书房电脑": "e.g. Study PC",
    "提示：USB 透传需使用核心板原生 USB 口，并在 Arduino IDE 中设置 USB CDC On Boot = Enabled。": "Tip: USB bridge needs the board's native USB port and USB CDC On Boot = Enabled in Arduino IDE.",
    "配对码用于生成 ESP-NOW 的链路标识，不同配对码互不串台。修改后请确保两块板都应用了同样的值。": "The pair code identifies the ESP-NOW link; different codes never cross. Apply the same value on both boards.",
    "两枚 ESP32-S3 通过 ESP-NOW 直连，为两台电脑提供串口、USB 与大模型三条通道。所有数据只在两块核心板之间飞行。": "Two ESP32-S3 boards link directly over ESP-NOW, bridging UART, USB and LLM traffic for two computers. Data stays between the boards.",
    "ESP32-S3 无线透传": "ESP32-S3 wireless bridge",
    "服务端": "Server",
    "客户端": "Client",
    "监听地址": "Listening on",
    "超时": "Timeout",
    "服务端回复上限": "Server reply limit",
    "无线配对": "WIRELESS PAIRING",
    "两块核心板必须一致": "Must match on both boards",
    "配对码": "Pair code",
    "无线信道": "Channel",
    "清除当前配对": "Clear pairing",
    "文件与接收": "FILES & RECEIVE",
    "落盘位置": "Download location",
    "更改": "Change",
    "接收完成后自动打开所在文件夹": "Open the folder when a transfer completes",
    "传输期间阻止电脑休眠": "Prevent sleep during transfers",
    "无线大模型": "WIRELESS LLM",
    "OpenAI 兼容接口": "OpenAI-compatible API",
    "本机角色": "Role",
    "服务端：本机提供模型": "Server · this PC provides the model",
    "客户端：调用对端模型": "Client · use the remote model",
    "服务地址": "Server URL",
    "可选，LM Studio 通常留空": "Optional; usually empty for LM Studio",
    "默认模型": "Default model",
    "获取列表": "List models",
    "温度": "Temperature",
    "回复上限": "Reply limit",
    "回复超时": "Timeout",
    "系统提示": "System prompt",
    "系统提示词": "System prompt",
    "测试本地模型服务": "Test local model service",
    "客户端模式 · 由对端提供服务": "Client mode · served by peer",
    "由服务端决定": "Set by server",
    "服务端单次回复的输出上限；上下文窗口由模型加载时决定。": "Max output per reply; context is set when the model loads.",
    "服务端等待模型返回的最长时间。": "How long the server waits for the model.",
    "由服务端设置；客户端会同步显示服务端实际使用的上限。": "Set by the server; the client mirrors the effective value.",
    "由服务端设置；客户端只负责等待结果。": "Set by the server; the client only waits.",
    "服务端模式：填好服务地址后点「获取列表」选择模型；Ollama / LM Studio 均可。「回复上限」是单次输出，保存后自动同步到客户端；上下文窗口由加载模型时决定。": "Server: enter the URL, choose a model with List models. Reply limit is output per call; context is set by the loaded model.",
    "客户端模式：服务地址、模型、回复上限与超时均由对端同步；本机只需连接核心板。": "Client: URL, model, reply limit and timeout sync from the peer; just connect the board.",
    "版本": "Version",
    "协议 v1 · 1 KiB 帧 · CRC16 · SHA-256 文件校验": "Protocol v1 · 1 KiB frames · CRC16 · SHA-256",
    # LLM page
    "跨网络 · 经 ESP-NOW 转发 · 兼容 LM Studio / Ollama 的 OpenAI 接口": "Across networks over ESP-NOW · OpenAI-compatible with LM Studio / Ollama",
    "等待选择模型": "No model selected",
    "模型名称": "Model name",
    "让另一台电脑的算力，穿过空气来到这里": "Borrow the other computer's compute, through the air",
    "一台电脑运行 LM Studio 或 Ollama 作为服务端；另一台电脑连接自己的 ESP32-S3，": "One PC runs LM Studio or Ollama as the server; the other uses its own ESP32-S3",
    "即可在完全不同的网络里使用它的大模型。": "to use that model from a completely different network.",
    "本机角色": "LOCAL ROLE",
    "决定谁提供模型": "Who serves the model",
    "模型服务端": "Model server",
    "模型客户端": "Model client",
    "本机运行 LM Studio / Ollama，等待远端调用。": "Runs LM Studio / Ollama and waits for remote requests.",
    "通过 ESP32-S3 无线链路调用另一台电脑的大模型。": "Calls the other PC's model over the ESP32-S3 link.",
    "切换角色": "Switch role",
    "测试": "Test",
    "通道状态": "LINK STATUS",
    "端到端加密由配对码隔离": "Isolated by the pair code",
    "等待连接": "Waiting for link",
    "对端：—": "Peer: —",
    "本次会话请求：0": "Requests this session: 0",
    "使用建议": "TIPS",
    "让回答更稳定": "For steadier answers",
    "清空当前对话": "Clear conversation",
    "问点什么… Enter 发送，Shift+Enter 换行": "Ask anything… Enter to send, Shift+Enter for a new line",
    "发送": "Send",
    "等待": "Waiting",
    # Dialogs / about
    "作者": "AUTHORS",
    "产品与硬件验证": "Product & hardware validation",
    "架构与实现": "Architecture & implementation",
    "关闭": "Close",
    "关于 WarmLink": "About WarmLink",
}

# Reverse lookup for callers that need Chinese when the current UI is English.
ZH_TEXT = {value: key for key, value in EN_TEXT.items() if key != value}


class LanguageManager(QObject):
    changed = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.language = ZH

    def set_language(self, language: str, config=None) -> None:
        language = EN if language == EN else ZH
        changed = language != self.language
        self.language = language
        if config is not None:
            config.set("ui_language", language)
            config.save()
        if changed:
            self.changed.emit(language)


manager = LanguageManager()


def t(text: str) -> str:
    if manager.language == EN:
        return EN_TEXT.get(text, text)
    return ZH_TEXT.get(text, text)


def tf(text: str, **kwargs) -> str:
    return t(text).format(**kwargs)


def port_label(label: str) -> str:
    """Translate the transport suffix of a serial port label."""
    if manager.language != EN:
        return label
    return label.replace(" · 原生 USB", " · Native USB").replace(" · 串口", " · UART")


def apply_language(root: QWidget) -> None:
    """Translate static labels/buttons/placeholders under *root* in place.

    The first call captures the Chinese source strings as widget properties.
    Dynamic status labels are intentionally excluded; pages refresh those in
    their own ``retranslate`` methods.
    """
    en = manager.language == EN
    widgets = [root] + root.findChildren(QWidget)
    for widget in widgets:
        if widget.property("i18n_skip"):
            continue
        if isinstance(widget, (QLabel, QAbstractButton)) and not isinstance(widget, QLineEdit):
            source = widget.property("i18n_source")
            if source is None:
                source = widget.text()
                widget.setProperty("i18n_source", source)
            if source in EN_TEXT:
                target = EN_TEXT[source] if en else source
                if widget.text() != target:
                    widget.setText(target)
        if isinstance(widget, QLineEdit):
            source = widget.property("i18n_placeholder")
            if source is None:
                source = widget.placeholderText()
                widget.setProperty("i18n_placeholder", source)
            if source in EN_TEXT:
                widget.setPlaceholderText(EN_TEXT[source] if en else source)
        if isinstance(widget, QPlainTextEdit):
            source = widget.property("i18n_placeholder")
            if source is None:
                source = widget.placeholderText()
                widget.setProperty("i18n_placeholder", source)
            if source in EN_TEXT:
                widget.setPlaceholderText(EN_TEXT[source] if en else source)
        if widget.toolTip():
            source = widget.property("i18n_tooltip")
            if source is None:
                source = widget.toolTip()
                widget.setProperty("i18n_tooltip", source)
            if source in EN_TEXT:
                widget.setToolTip(EN_TEXT[source] if en else source)


def set_combo_source(combo: QComboBox, texts: list[str]) -> None:
    for i, text in enumerate(texts):
        if i < combo.count():
            combo.setItemData(i, text, 0x0101)
