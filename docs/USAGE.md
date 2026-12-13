# WarmLink 使用说明

适用桌面端 **v1.3.7**、固件 **v1.0.9**（协议 v1）。

## 1. 快速开始

### 1.1 烧录固件

1. 用 Arduino IDE 打开 `firmware/WarmLink/WarmLink.ino`；
2. 开发板选择 `ESP32S3 Dev Module`；
3. 关键设置：
   - `USB CDC On Boot: Enabled`
   - `USB Mode: Hardware CDC and JTAG`
   - PSRAM 可关闭，Flash 按核心板实际容量选择；
4. 编译上传到两块核心板。

两块板必须烧同一份固件。固件使用 UART0 与电脑通信：GPIO44 是 ESP32-S3 的 U0RXD，GPIO43 是 U0TXD；USB-UART 的 TX 接板子 RX（44），RX 接板子 TX（43），GND 必须共地。

> **v1.0.9 必须重新烧录。** v1.0.7 把 USB/UART 的 RX 环形缓冲从 256 B 扩大到 4096 B；v1.0.8/1.0.9 为 24 片文件窗口扩到 16384 B，并把 ESP-NOW 队列扩到 192。烧完后 `doctor.py` 应显示 `fw: 1.0.9`。独立测试 `test_usb/test_usb_bridge.py --size 900` 已双向 PASS。

### 1.2 接线

| 接法 | 电脑识别 | 适用 |
| --- | --- | --- |
| USB-UART 桥 | `USB-SERIAL CH340` / `CP210x` | 串口透传、调试 |
| 原生 USB | `USB JTAG/serial debug unit` | USB 透传 |

不要同时把 USB-UART 和原生 USB 接到同一块板再分别打开；一个模式只选一个端口。

更完整的电平、供电、单向不通排查见 **[接线与链路检查](WIRING.md)**。

### 1.3 启动

- 同一台电脑只跑一个实例：双击 `start_warmlink.bat`。
- 同一台电脑同时跑服务端和客户端：分别双击 `start_server.bat` 和 `start_client.bat`。两个脚本使用独立的配置和日志目录，避免互相覆盖。

首次启动会在 `%APPDATA%\WarmLink\` 创建配置、日志和接收目录。使用独立脚本时分别是 `%APPDATA%\WarmLink-Server\` 和 `%APPDATA%\WarmLink-Client\`。

### 1.4 配对

两块板的配对码、信道必须一致，默认 `WARM-LINK` / 6。上电后 1～2 秒自动配对，界面显示“已配对 · 在线”。可用：

```powershell
python tools\doctor.py COM5 COM6
```

看到两边互相指向对方 MAC、`paired=True`、`online=True` 即链路正常。

## 2. 三种模式

### 2.1 串口透传

选择「串口透传」→ 选 USB-UART 端口 → 连接。

- **聊天**：文字消息，支持中文；
- **终端**：应用层字节流，支持 UTF-8/HEX、自动回车；不是虚拟 COM 口，刷机请直接用 Arduino IDE 连板子；
- **文件**：拖拽或选择文件，接收端落盘并做 SHA-256 校验。

### 2.2 USB 透传

选择「USB 透传」→ 选带“原生 USB”字样的端口 → 连接。聊天、终端、文件与串口模式相同，数据走 ESP32-S3 芯片原生 USB CDC，不经过 CH340。

### 2.3 无线大模型

服务端电脑（跑模型）：

1. 启动 LM Studio 的 Local Server（默认 `http://127.0.0.1:1234/v1`）或 `ollama serve`；
2. WarmLink → 设置 → 本机角色选 **服务端**；
3. 填服务地址，点「获取列表」选择模型；
4. 按需设置「回复上限」「回复超时」，保存。

客户端电脑：

1. 设置 → 本机角色选 **客户端**，保存；
2. 连接自己的核心板；
3. 打开「无线大模型」，直接提问。模型名、回复上限和超时会从服务端同步。

视觉问答：服务端加载 `qwen2.5-vl`、`llava` 等视觉模型；客户端点「＋ 图片」，选图、输入问题、发送。图片会先经文件通道传到服务端，再以 OpenAI 多模态格式请求模型。

## 3. 文件传输

- 协议固定 512 B 分片，SHA-256 校验，单文件上限 32 MB；
- v1.2.2 使用 stop-and-wait：一次发一片、逐片确认、1.5 秒未确认就重传，优先保证 24 MB 级文件能完成；
- 接收端先写 `.warmlink-part`，校验通过后才改成正式文件名；
- 同机双实例时，服务端和客户端的接收目录要不同；`start_server.bat` / `start_client.bat` 已自动分开配置目录，但接收目录仍建议在设置里确认。

速度说明：stop-and-wait 会比滑窗慢，这是为了绕开固件端 6 槽队列和单槽重组在突发流量下的丢帧。若稳定后再追求吞吐，需要同步改固件队列/重组，而不是只把桌面端窗口调大。

## 4. 设置

- **回复上限**：单次输出上限，服务端可改（64～131072）；客户端显示“由服务端决定”，保存时不会覆盖服务端值；
- **回复超时**：服务端等待模型的时间；
- **上下文窗口**：由 LM Studio / Ollama 加载模型时决定，客户端不能远程修改；客户端只发送对话历史，服务端按模型能力处理；
- **模型列表**：服务端点「获取列表」读 `/v1/models`；客户端聊天页「刷新」由服务端转发列表；
- **模型信息**：服务端保存模型后，presence 会把模型名、回复上限、超时同步给客户端，聊天页标题和底部提示会自动更新。

### 4.1 语言与关于

- 标题栏右上角的 **EN / 中** 按钮可一键切换界面语言；设置页顶部也有“界面语言”下拉。
- 语言选择会写入 `config.json`，下次启动保持。
- 侧栏底部 **关于**（About）会打开软件介绍，包含协议版本和作者：**deepseek大肥鱼**（架构与实现）、**HansonHZ**（产品与硬件验证）。
- “关于”里的“打开使用说明”会直接打开 `docs/USAGE.md`。

## 5. 排错

### 5.1 文件 0 B / 传输超时

1. 确认两端都是 **v1.3.6**，不是旧 exe；
2. 确认接收目录存在且可写，两个实例的接收目录不同；
3. 看两端日志：
   - 默认：`%APPDATA%\WarmLink\logs\warmlink.log`
   - 独立脚本：`%APPDATA%\WarmLink-Server\logs\warmlink.log`、`%APPDATA%\WarmLink-Client\logs\warmlink.log`
4. 正常日志应出现 `file offer`、`receiving`、分片进度、`file complete`；
5. 如果一直停在 0 B，把两端日志最后 100 行一起提供，重点看 `file ack`、`file begin`、`timeout`。

### 5.2 大模型一直“处理中”，LM Studio 没反应

按顺序检查：

1. 服务端设置里角色确实是 **服务端**，不是客户端；
2. 服务地址是 `http://127.0.0.1:1234/v1`，LM Studio 的 Local Server 已启动；
3. 服务端日志出现 `LLM request received`：
   - 没有：请求没到服务端，检查配对、USB/UART 连接、两端版本；
   - 有：请求已到 WarmLink，检查模型名、LM Studio 日志和端口；
4. 客户端等待 20 秒会提示超时，不再无限等待；
5. 同机双实例务必用 `start_server.bat` / `start_client.bat`，旧方式会让两个实例共用一个配置，角色可能被另一边覆盖。

### 5.3 doctor 显示 NO

- 检查 USB-UART 接线：桥 TX→板 RX（44），桥 RX→板 TX（43），GND 共地；
- 确认波特率 921600；
- 确认没有别的串口工具占用 COM 口；
- 固件必须是包含 UART0 修复的版本。

### 5.4 日志位置

| 内容 | 路径 |
| --- | --- |
| 配置 | `%APPDATA%\WarmLink\config.json`（独立脚本对应 `WarmLink-Server` / `WarmLink-Client`） |
| 日志 | 同目录下 `logs\warmlink.log` |
| 接收文件 | 设置页显示的目录，默认 `Downloads\WarmLink` |

## 6. 安卓

`android/` 是原生 Android USB-OTG MVP 源码，已实现 USB CDC 连接、聊天、大模型对话，暂未实现终端和文件传输。当前开发机没有 Android SDK/JDK 17，仓库未附带 APK；用 Android Studio 打开 `android/` 构建，详见 `android/README.md`。
