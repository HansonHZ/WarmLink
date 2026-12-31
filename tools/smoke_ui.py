"""Offscreen UI smoke test + screenshot generator.

Run:  python tools/smoke_ui.py
Screenshots are written to docs/screenshots/.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform.startswith("win"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("WARMLINK_DATA_DIR", str(ROOT / ".tmp" / "config"))
os.environ.setdefault("WARMLINK_RECEIVE_DIR", str(ROOT / ".tmp" / "received"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QColor, QImage, QPainter, QPen, QPixmap  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication, QFrame, QLabel  # noqa: E402

from warmlink.core.config import Config  # noqa: E402
from warmlink.core.session import SessionController  # noqa: E402
from warmlink.ui.main_window import MainWindow  # noqa: E402
from warmlink.ui.theme import COLORS, apply_theme  # noqa: E402


def populate(window: MainWindow) -> None:
    uart = window.uart_page
    uart.session.state_changed.emit("ready", "COM5 · 921600 · 已就绪")
    uart.session.ready_changed.emit(True)
    uart.session.link_status.emit({"paired": True, "online": True, "rssi": -58, "latency_ms": 11.6})
    uart.session.presence_changed.emit(
        {"nickname": "电脑 B · ESP32-S3", "mode": "uart", "peer": "A1B2C3D4E5F6"}
    )
    uart.latency.setText("12 ms")
    uart.link_pill.set_status("设备就绪", "success")
    window.port_combo.clear()
    window.port_combo.addItem("COM5 · USB-SERIAL CH340", "COM5")
    window.port_combo.addItem("COM6 · 原生 USB", "COM6")
    window.port_combo.setCurrentIndex(0)
    window.connect_button.setText("断开")
    window.connect_button.setProperty("role", "danger")
    window.connect_button.style().unpolish(window.connect_button)
    window.connect_button.style().polish(window.connect_button)
    window.side_port.setText("COM5")
    window.pair_code_label.setText("WARM-LINK")
    window.pair_hint_label.setText("信道 6 · ESP-NOW 点对点")

    settings = window.settings_page
    settings.port_combo.clear()
    settings.port_combo.addItem("COM5 · USB-SERIAL CH340", "COM5")
    settings.port_combo.addItem("COM6 · 原生 USB", "COM6")
    settings.port_combo.setCurrentIndex(0)
    settings.dir_edit.setText(r"C:\Users\demo\Downloads\WarmLink")
    settings.dir_edit.setCursorPosition(0)
    uart._add_bubble(
        "下午好呀，两块核心板已经配对成功了。现在这条消息是从另一台电脑经 ESP-NOW 过来的。",
        mine=False,
        nickname="电脑 B · ESP32-S3",
        color=COLORS["teal"],
    )
    uart._add_bubble(
        "收到，链路很稳！我这边准备把固件、日志和一张参考图一起传过去。",
        mine=True,
        nickname="我",
    )
    uart._add_bubble(
        "好的，文件页可以直接拖放。传输完成后会自动做 SHA-256 校验，校验失败会重传。",
        mine=False,
        nickname="电脑 B · ESP32-S3",
        color=COLORS["teal"],
    )

    terminal = uart
    terminal.term_output.appendPlainText(
        "[23:02:11.204] ESP-ROM:esp32s3-20210327\n"
        "[23:02:11.205] Build:Mar 27 2021\n"
        "[23:02:11.206] rst:0x1 (POWERON),boot:0x8 (SPI_FAST_FLASH_BOOT)\n"
        "[23:02:11.612] I (31) boot: ESP-IDF v5.5 2nd stage bootloader\n"
        "[23:02:11.812] I (231) cpu_start: Pro cpu up.\n"
        "[23:02:12.004] I (423) warmlink: ESP-NOW ready, channel 1\n"
        "[23:02:12.007] I (426) warmlink: peer A1:B2:C3:D4:E5:F6 paired\n"
        "[23:02:12.510] I (929) bridge: UART0 921600 8N1, USB CDC ready\n"
        "[23:02:12.514] I (933) bridge: waiting for host HELLO …\n"
        "[23:02:12.918] I (1337) host: HELLO ok fw=1.0.0 proto=1\n"
    )
    terminal.term_rx.setText("接收 1.8 KB")
    terminal.term_tx.setText("发送 436 B")
    terminal.term_status.setText("COM5 · 921600 8N1 · 已连接")

    files = uart
    files.recv_dir_label.setText(r"C:\Users\demo\Downloads\WarmLink")
    files.dir_value.setText(r"~\Downloads\WarmLink")
    files._on_send_progress(
        {
            "transfer_id": "demo-send",
            "name": "warmlink-firmware-v1.0.0.bin",
            "size": 1_572_864,
            "transferred": 1_101_004,
            "done": 1_101_004,
            "percent": 70,
            "speed": 43_200,
            "eta": 11,
            "direction": "send",
        }
    )
    files._on_recv_offer(
        {
            "transfer_id": "demo-recv",
            "name": "参考图 · 暖色界面.png",
            "size": 842_240,
            "direction": "receive",
        }
    )
    files._on_recv_progress(
        {
            "transfer_id": "demo-recv",
            "name": "参考图 · 暖色界面.png",
            "size": 842_240,
            "transferred": 842_240,
            "done": 842_240,
            "percent": 100,
            "speed": 38_400,
            "eta": 0,
            "direction": "receive",
        }
    )
    for card in files.findChildren(QFrame):
        if card.objectName() == "TransferCard":
            for child in card.findChildren(QLabel):
                if "temp" in child.text() or ".tmp" in child.text():
                    child.setText(r"保存到 C:\Users\demo\Downloads\WarmLink")
    files._on_recv_done(
        {
            "transfer_id": "demo-recv",
            "name": "参考图 · 暖色界面.png",
            "size": 842_240,
            "path": r"C:\Users\demo\Downloads\参考图 · 暖色界面.png",
            "direction": "receive",
        }
    )

    usb = window.usb_page
    usb.session.presence_changed.emit({"nickname": "电脑 A · ESP32-S3", "mode": "usb", "peer": "0F1E2D3C4B5A"})
    usb._add_bubble(
        "USB 通道已就绪，这端用的是芯片原生 USB，不经过 CH340。",
        mine=False,
        nickname="电脑 A · ESP32-S3",
        color=COLORS["blue"],
    )
    usb._add_bubble("明白，那我直接把调试日志从这个口发出去。", mine=True, nickname="我")

    llm = window.llm_page
    llm._is_server = False
    llm._active_request = "demo"
    llm._add_user("帮我把这段 ESP-NOW 配对失败的错误日志分析一下，并给出排查顺序。")
    bubble = llm._ensure_assistant("demo")
    bubble.set_markdown(
        "### 排查顺序\n\n"
        "1. **确认信道一致**：两块核心板必须处于同一 Wi-Fi 信道，默认 `channel 1`。\n"
        "2. **检查配对码**：长度需不少于 4 位，两端完全一致。\n"
        "3. **观察 MAC 白名单**：先执行「清除配对」，再重新上电让两端重新交换 MAC。\n\n"
        "> 如果串口日志里出现 `send cb`，说明射频已初始化，但 peer 还没有绑定。\n\n"
        "| 现象 | 可能原因 | 处理 |\n| --- | --- | --- |\n"
        "| 一直 waiting | 信道不同 | 两端设为同一信道 |\n"
        "| 配对后离线 | 距离/干扰 | 缩短距离或换信道 |\n",
        done=True,
    )
    bubble.status.setText("完成 · 186 tokens")
    llm.link_pill.set_status("无线链路正常", "success")
    llm.ready_value.setText("核心板已连接 · 客户端模式")
    llm.peer_value.setText("对端：电脑 B · 模型服务")
    llm.rssi_value.setText("RSSI：-56 dBm")
    llm.requests_value.setText("本次会话请求：3")
    llm.model_combo.addItem("qwen2.5-7b-instruct")
    llm.model_combo.setCurrentText("qwen2.5-7b-instruct")
    llm.state_hint.setText("可以继续提问")


def main() -> int:
    app = QApplication([])
    app.setStyle("Fusion")
    apply_theme(app)

    config = Config()
    config.set("auto_connect", False)
    config.set("port", "COM5")
    llm_config = config.llm()
    llm_config.update(
        {
            "role": "client",
            "model": "qwen2.5-7b-instruct",
            "base_url": "http://127.0.0.1:1234/v1",
        }
    )
    config.apply_llm(llm_config)
    session = SessionController(config)
    window = MainWindow(session)
    window.resize(1440, 1040)
    window.show()
    QTest.qWait(300)
    populate(window)
    llm = window.llm_page
    llm.refresh_settings()
    llm.role_pill.set_status("客户端", "success")
    QTest.qWait(800)
    window.toast.hide()

    out = ROOT / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    shots = [
        (0, "01-uart-chat.png"),
        (0, "02-uart-terminal.png"),
        (0, "03-uart-files.png"),
        (1, "04-usb-chat.png"),
        (2, "05-llm-chat.png"),
        (3, "06-settings.png"),
    ]
    for index, name in shots:
        window._navigate(index)
        if index == 1:
            window.port_combo.setCurrentIndex(1)
            window.side_port.setText("COM6")
        if index in (2, 3):
            window.port_combo.setCurrentIndex(0)
            window.side_port.setText("COM5")
        if index == 0:
            page = window.uart_page
            page.segmented.select(0 if "chat" in name else 1 if "terminal" in name else 2)
        if index == 3:
            window.settings_page.dir_edit.setText(r"C:\Users\demo\Downloads\WarmLink")
            window.settings_page.port_combo.setCurrentIndex(0)
        QTest.qWait(220)
        if index == 0 and "chat" in name:
            page = window.uart_page
            page.chat_scroll.verticalScrollBar().setValue(page.chat_scroll.verticalScrollBar().maximum())
            QTest.qWait(80)
        pixmap = window.grab()
        path = out / name
        if not pixmap.save(str(path), "PNG"):
            print(f"failed to save {path}")
            return 2
        print(f"saved {path}  {pixmap.width()}x{pixmap.height()}")

    # Vision preview + a multimodal answer, for the feature screenshot.
    window._navigate(2)
    llm._clear_chat()
    sample = ROOT / ".tmp" / "vision-demo.png"
    sample.parent.mkdir(exist_ok=True)
    canvas = QImage(720, 420, QImage.Format_RGB32)
    canvas.fill(QColor("#FBF1E8"))
    painter = QPainter(canvas)
    painter.setPen(QPen(QColor("#EADDD2"), 2))
    painter.setBrush(QColor("#F26B57"))
    painter.drawRoundedRect(40, 40, 240, 150, 18, 18)
    painter.setBrush(QColor("#2FAE9B"))
    painter.drawRoundedRect(300, 60, 180, 110, 18, 18)
    painter.setBrush(QColor("#F2B84B"))
    painter.drawEllipse(520, 50, 130, 130)
    painter.setPen(QPen(QColor("#5B4B41"), 3))
    painter.drawText(60, 250, "WarmLink · 暖色界面参考")
    painter.end()
    canvas.save(str(sample), "PNG")
    prepared = llm._prepare_image(str(sample))
    llm._image_path = prepared
    thumb = QPixmap(str(prepared))
    if not thumb.isNull():
        llm.image_thumb.setPixmap(
            thumb.scaled(58, 44, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        )
    llm.image_name.setText(f"{sample.name} · {prepared.stat().st_size / 1024:.0f} KB")
    llm.image_bar.show()
    llm._add_user("这张图的配色和布局怎么样？", image_path=prepared)
    vb = llm._ensure_assistant("vision-demo")
    vb.set_markdown(
        "### 观察\n\n"
        "- 奶油底 + 珊瑚橙主色，青绿作为在线态点缀，整体是暖色、低饱和的搭配；"
        "左侧导航分区清楚。\n"
        "- 珊瑚与青绿对比明确，黄橙色圆点适合做状态强调，但大面积使用会抢内容。\n"
        "- 建议正文保持现在的字号，右侧信息栏只放一条结论，避免堆叠。",
        done=True,
    )
    vb.status.setText("完成 · 视觉模型")
    llm.model_combo.clear()
    llm.model_combo.addItem("qwen2.5-vl-7b-instruct")
    llm.model_combo.setCurrentText("qwen2.5-vl-7b-instruct")
    if llm.model_combo.lineEdit():
        llm.model_combo.lineEdit().setCursorPosition(0)
    llm.model_title.setText("qwen2.5-vl-7b-instruct")
    llm.state_hint.setText("可以继续提问")
    QTest.qWait(250)
    llm.scroll.verticalScrollBar().setValue(llm.scroll.verticalScrollBar().maximum())
    QTest.qWait(120)
    pixmap = window.grab()
    vision_path = out / "07-vision.png"
    if not pixmap.save(str(vision_path), "PNG"):
        print(f"failed to save {vision_path}")
        return 2
    print(f"saved {vision_path}  {pixmap.width()}x{pixmap.height()}")

    window.close()
    session.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
