# WarmLink 暖联

**ESP32-S3 双板无线透传工作台** · 串口 / USB / 跨网大模型

WarmLink 让两台电脑各接一块 ESP32-S3 核心板，通过 **ESP-NOW** 直连，提供三条通道：

| 模式 | 用途 | 数据路径 |
| --- | --- | --- |
| 串口透传 | 聊天、终端调试、文件传输 | PC ↔ USB-UART ↔ ESP32-S3 ↔ ESP-NOW ↔ ESP32-S3 ↔ USB-UART ↔ PC |
| USB 透传 | 同上，使用芯片原生 USB CDC | PC ↔ 原生 USB ↔ ESP32-S3 ↔ ESP-NOW ↔ ESP32-S3 ↔ 原生 USB ↔ PC |
| 无线大模型 | 跨网络调用另一台电脑的 LM Studio / Ollama | 客户端 PC ↔ ESP32-S3 ↔ ESP-NOW ↔ ESP32-S3 ↔ 服务端 PC ↔ 本地模型 |

界面使用 **Python 3 + PyQt5**，无需浏览器；所有业务数据只经过两块核心板，不经过云服务。界面支持 **中文 / English** 一键切换，并内置“关于 WarmLink”，介绍软件、协议与作者。桌面端支持 **Windows 10/11** 和 **Ubuntu 20.04+**。

> 当前公开版本 **v1.3.8**。发布说明见 [docs/RELEASE_NOTES_v1.3.8.md](docs/RELEASE_NOTES_v1.3.8.md)，公开包脱敏规则见 [docs/SANITIZATION.md](docs/SANITIZATION.md)。

> **大文件 / 大模型请求必须使用固件 v1.0.9。** v1.0.7 把两路 RX 缓冲扩大到 4096 B；v1.0.8/1.0.9 为 24 片窗口继续扩到 16384 B，并把 ESP-NOW 队列扩到 192。刷完两端状态栏应显示 `fw: 1.0.9`。

![串口透传聊天](docs/screenshots/01-uart-chat.png)

| 文件传输 | 无线大模型 |
| --- | --- |
| ![文件传输](docs/screenshots/03-uart-files.png) | ![无线大模型](docs/screenshots/05-llm-chat.png) |

| 终端 | 设置 |
| --- | --- |
| ![终端](docs/screenshots/02-uart-terminal.png) | ![设置](docs/screenshots/06-settings.png) |

![视觉问答](docs/screenshots/07-vision.png)

| English UI | 关于 / About |
| --- | --- |
| ![English settings](docs/screenshots/09-settings-en.png) | ![About](docs/screenshots/10-about-en.png) |

## 技术选型

**Python + PyQt5** 是这次需求里性价比最高的选择：

- `pyserial` 直接枚举 COM5/COM6 以及 Linux 的 `/dev/ttyUSB*`、`/dev/ttyACM*`，省去自己写 USB CDC 驱动；
- pyserial 读线程与 Qt 主线程分离，界面不会卡；
- `requests` 直接对接 LM Studio / Ollama 的 OpenAI 兼容接口；
- 单文件 `.ino` + 桌面端都在一个仓库里，Arduino IDE 刷机、Python 调界面，迭代最快。

如果后续要做“虚拟 COM 口”给 esptool 用，Python 不是瓶颈，瓶颈在 Windows 内核驱动（com0com 等）；如果要做 7×24 后台服务，建议把核心协议抽成 Rust/Go 的本地服务，Qt 只做壳。当前版本优先“能跑、能看、能改”，没有过度设计。

## 快速开始

### 1. 刷入固件

用 Arduino IDE 分别给两块 ESP32-S3 刷 `firmware/WarmLink/WarmLink.ino`，两块板使用**同一份固件、同一配对码、同一信道**。

Arduino IDE 关键设置：

```text
开发板            : ESP32S3 Dev Module
USB CDC On Boot   : Enabled        ← 必须
USB Mode          : Hardware CDC and JTAG
Flash Size        : 按核心板实际容量（4/8/16 MB）
Upload Speed      : 921600
```

> 固件会检查 `ARDUINO_USB_CDC_ON_BOOT`；未开启会直接编译报错，这是有意防止 USB 模式不可用。

### 2. 安装桌面端

需要 Python 3.10+。

**Windows 10/11：**

```bat
install_deps.bat
start_warmlink.bat
```

**Ubuntu 20.04+：**

```bash
chmod +x install_deps.sh start_warmlink.sh start_server.sh start_client.sh
./install_deps.sh
./start_warmlink.sh
```

`install_deps.sh` 会创建 `.venv`、安装 PyQt5 与依赖，并给出缺失的 `python3-venv`、中文字体或 `xdg-utils` 提示。也可以手动：

```bash
python3 -m pip install -r requirements.txt
python3 main.py
```

Ubuntu 上把端口用户加入串口组（重新登录后生效）：

```bash
sudo usermod -aG dialout "$USER"
sudo apt install fonts-noto-cjk xdg-utils
```

### 3. 连接与配对

1. 两块核心板上电，等待 1–2 秒自动发现；
2. 电脑 A 选择 `COM5`（USB-UART 桥；Linux 下通常是 `/dev/ttyUSB0`、`/dev/ttyUSB1`），电脑 B 选择 `COM6`；若某块核心板引出了原生 USB（Linux 下常见 `/dev/ttyACM0`），可在 USB 模式里选它；
3. 点击右上角 **连接**；状态变为 **已配对 · 在线**；
4. 若未自动配对，在「设置与关于 → 无线配对」中确认两端的配对码与信道完全一致，保存后重新上电。

默认配对码 `WARM-LINK`，默认信道 `6`。

### 4. 三种模式

- **串口透传**：左侧选择「串口透传」，在「聊天 / 终端 / 文件」间切换；
- **USB 透传**：选择「USB 透传」，端口选择带 `原生 USB` 标记的 ESP32-S3 口；
- **同机双实例**：Windows 运行 `start_server.bat` / `start_client.bat`；Linux 运行 `./start_server.sh` / `./start_client.sh`。两个实例使用独立配置和日志目录，避免互相覆盖；
- **无线大模型**：
  - 服务端电脑：运行 LM Studio Local Server 或 `ollama serve`，在「设置」中选择 **服务端**，填写服务地址，点「获取列表」选择模型；
  - 客户端电脑：选择 **客户端**，连接自己的核心板，在「无线大模型」页直接提问；
  - 两台电脑不需要在同一网络，但两块核心板必须已完成 ESP-NOW 配对。
  - 视觉问答：服务端加载视觉模型后，客户端点「＋ 图片」，选图并输入问题发送。

详细步骤、接线、排错见 **[使用说明](docs/USAGE.md)**；电平/供电/单向不通见 **[接线与链路检查](docs/WIRING.md)**；USB 透传的独立测试见 **[test_usb/README.md](test_usb/README.md)**；版本与协议见 **[版本说明](docs/VERSION.md)**。

## 功能细节

- **聊天**：UTF-8 文本、时间戳、送达状态、对端昵称与 RSSI；
- **终端**：UTF-8 / HEX 发送、自动回车、自动滚动、收发统计；
- **文件**：拖拽或选择文件，512 B 分片 + stop-and-wait（逐片确认、1.5 s 重传）+ SHA-256 校验；单文件上限 32 MB（协议 `part` 为 16 位）；接收端先写 `.warmlink-part`，校验通过才改名；
- **大模型**：OpenAI 兼容接口（LM Studio / Ollama `/v1`），流式输出、停止生成、模型列表刷新、服务端/客户端角色切换；客户端自动同步服务端的模型名、单次回复上限和超时；
- **视觉问答**：聊天输入框点「＋ 图片」，图片会先压到最长边 768 px 的 JPEG，经文件通道传到服务端，再以 OpenAI 多模态 `image_url` 发给视觉模型；服务端需要加载 `qwen2.5-vl`、`llava` 等支持图片的模型；
- **模型列表**：设置页「获取列表」可读取服务端 `/v1/models`；客户端在聊天页「刷新」由服务端转发模型列表，选中后立即用于下一次提问；
- **配置**：端口、波特率、配对码、信道、昵称、接收目录、模型参数均持久化；
- **日志**：Windows `%APPDATA%\WarmLink\logs\warmlink.log`；Linux `~/.config/WarmLink/logs/warmlink.log`（滚动保留）。

## 项目结构

```text
main.py                    启动入口
warmlink/
  app.py                   应用初始化、字体、日志、异常兜底
  core/
    protocol.py            Host 帧 / App 帧 / CRC16
    serial_link.py         pyserial + Qt 事件循环、端口识别
    session.py             握手、心跳、聊天/终端/文件/LLM 路由
    transfers.py           分片、滑窗、ACK、SHA-256 落盘
    llm.py                 OpenAI 兼容流式客户端
    config.py              配置与默认目录
    platform_support.py    Windows/Linux 路径、打开外部程序
  ui/
    theme.py               暖色主题 QSS、跨平台字体选择
    desktop.py             使用系统默认程序打开文件/文件夹
    components.py          卡片、气泡、Markdown、开关等
    main_window.py         侧栏、顶栏、页面路由
    pages/                 串口/USB、大模型、设置
firmware/WarmLink/         Arduino 固件（无第三方依赖）
android/                    安卓 USB-OTG MVP 工程（见 android/README.md）
tests/test_core.py         协议 / 传输 / LLM 解析测试
docs/                      使用说明、版本说明、界面截图
tools/                     界面截图与冒烟脚本
```

## 测试

```bat
python -m unittest discover -s tests -v
```

覆盖 CRC、Host 帧噪声恢复、App 帧 Unicode/分片、长上下文压缩、重复 FILE_BEGIN 重发 ACK、5000 字节文件往返 SHA-256、文件名净化、32 MB 上限拒绝、OpenAI/Ollama 增量解析，以及 Linux/Windows 字体、配置目录、XDG 下载目录与外部打开命令的选择逻辑。

## 已知边界

- 本版本的“终端”是**应用层字节流**，不是虚拟 COM 口；Arduino IDE / esptool 刷机请直接连接核心板，刷完再用 WarmLink 连接同一端口。
- 文件传输是应用层可靠传输，不是高速流；ESP-NOW 实际吞吐受信道、距离、干扰影响。
- 两台核心板必须同配对码、同信道；配对码用于生成链路密钥，但它是共享口令，不是企业级认证。
- 已在真实双板完成 UART0 握手、ESP-NOW 配对、聊天和 7.8 MB 文件传输验证；USB 模式下大文件仍建议先看日志确认 ACK。视觉模型和大模型回复需按你的 LM Studio/Ollama 环境实测。固件按 ESP32 core 3.3.0 编译，桌面端通过单元测试与界面冒烟测试。首次上板请先看 [使用说明的排错章节](docs/USAGE.md#排错)。
- 安卓手机接入方案见 [docs/ANDROID.md](docs/ANDROID.md)，可构建的原生 USB-OTG MVP 工程在 [android/README.md](android/README.md)；当前开发机没有 Android SDK/JDK 17，未生成 APK。
- **Ubuntu 兼容性**：已针对字体（Noto CJK / 文泉驿等自动回退）、`~/.config/WarmLink` 配置目录、XDG 下载目录、`xdg-open` / `gio open` 打开文件与文件夹、`/dev/ttyUSB*` / `/dev/ttyACM*` 端口以及 `.sh` 启动脚本做了适配，并通过 28 项单元测试（其中 11 项平台适配测试）与 Windows 界面冒烟。当前开发环境是 Windows，不能在本机实际启动 Ubuntu GUI；Ubuntu 真机首次运行请确认安装 `fonts-noto-cjk`、`xdg-utils` 并把用户加入 `dialout` 组。

## 版本

当前 **v1.3.8**。变更记录、协议版本与后续计划见 [docs/VERSION.md](docs/VERSION.md)。

## 作者

- **deepseek大肥鱼**：架构与实现
- **HansonHZ**：产品与硬件验证

## 安全与隐私

- 本项目没有遥测、账号系统或云端中转；配置保存在本机（Windows `%APPDATA%\WarmLink\config.json`，Linux `~/.config/WarmLink/config.json`），API Key 只用于本机向模型服务发请求。
- 配对码用于派生 ESP-NOW 链路密钥，但它是共享口令；不要在生产或不可信环境沿用默认的 `WARM-LINK`。
- 不要提交 `config.json`、日志、含本机路径/COM 口/MAC 的截图或测试记录；发布前请检查日志、本地配置与测试记录。

## 许可证

本项目采用 MIT License，详见 [LICENSE](LICENSE)。
