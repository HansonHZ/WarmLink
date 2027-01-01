# WarmLink 使用说明

适用桌面端 **v1.3.9**、固件 **v1.0.9**（协议 v1）。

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
| USB-UART 桥 | Windows `USB-SERIAL CH340` / `CP210x`；Linux `/dev/ttyUSB0`、`/dev/ttyUSB1` | 串口透传、调试 |
| 原生 USB | Windows `USB JTAG/serial debug unit`；Linux `/dev/ttyACM0` | USB 透传 |

不要同时把 USB-UART 和原生 USB 接到同一块板再分别打开；一个模式只选一个端口。

更完整的电平、供电、单向不通排查见 **[接线与链路检查](WIRING.md)**。

### 1.3 启动

**Windows**

- 同一台电脑只跑一个实例：双击 `start_warmlink.bat`。
- 同一台电脑同时跑服务端和客户端：分别双击 `start_server.bat` 和 `start_client.bat`。

**Ubuntu / Linux**

```bash
chmod +x install_deps.sh start_warmlink.sh start_server.sh start_client.sh
./install_deps.sh          # 首次运行：创建 .venv 并安装依赖
./start_warmlink.sh        # 普通单实例
./start_server.sh          # 同机双实例，服务端
./start_client.sh          # 同机双实例，客户端
```

也可以手动 `python3 -m pip install -r requirements.txt && python3 main.py`。如提示缺少 Qt 的 xcb 插件，安装 `libxcb-xinerama0`、`libxkbcommon-x11-0`；如提示 `venv` 不可用，安装 `python3-venv`。

首次启动的配置、日志和接收目录：

| 系统 | 单实例 | 服务端脚本 | 客户端脚本 |
| --- | --- | --- | --- |
| Windows | `%APPDATA%\WarmLink\` | `%APPDATA%\WarmLink-Server\` | `%APPDATA%\WarmLink-Client\` |
| Ubuntu | `~/.config/WarmLink/` | `~/.config/WarmLink-Server/` | `~/.config/WarmLink-Client/` |

Linux 下接收文件默认在 XDG 下载目录（通常是 `~/Downloads`，中文桌面可能是 `~/下载`）下的 `WarmLink` 子目录；设置了 `XDG_CONFIG_HOME` 时配置目录跟随它。旧版 `~/.warmlink` 若存在会迁移为 `~/.config/WarmLink` 的初始配置。

### 1.3.1 Ubuntu 字体与系统集成

- 推荐安装中文字体：`sudo apt install fonts-noto-cjk`，也可以安装 `fonts-wqy-zenhei` 或 `fonts-wqy-microhei` 后重新登录桌面。
- 应用启动时在 Linux 通过 `fc-list` 读取已安装字体并优先选择 Noto Sans CJK SC / 文泉驿等中文字体，不再在启动阶段用 Qt 逐个探测字体，避免部分 Ubuntu 的 PyQt5/fontconfig 组合发生段错误。
- 等宽字体使用 Ubuntu Mono / DejaVu Sans Mono / Liberation Mono / Noto Sans Mono 等；终端不依赖 Windows 字体。
- “打开使用说明”“打开接收目录”在 Linux 依次尝试 `xdg-open`、`gio open`，需要安装 `xdg-utils`；SFTP/远程桌面或没有默认文件管理器时可能打不开，可直接复制设置页显示的路径。
- 串口权限：`sudo usermod -aG dialout "$USER"`，注销并重新登录；插拔后确认出现 `/dev/ttyUSB0` 或 `/dev/ttyACM0`，必要时执行 `sudo chmod 666 /dev/ttyUSB0` 做临时验证。
- 如果 Qt 报 `Could not load the Qt platform plugin "xcb"`，安装 `libxcb-xinerama0 libxkbcommon-x11-0 libxcb-cursor0`；Wayland 桌面可用 `QT_QPA_PLATFORM=xcb ./start_warmlink.sh` 回退到 XWayland。
- 配置文件使用 UTF-8，JSON 中的中文路径和模型提示词无需额外设置；Linux 文件名区分大小写，不要把 `WarmLink` 写成 `warmlink`。

### 1.4 配对

两块板的配对码、信道必须一致，默认 `WARM-LINK` / 6。上电后 1～2 秒自动配对，界面显示“已配对 · 在线”。可用：

```powershell
python tools\doctor.py COM5 COM6
```

Ubuntu：

```bash
python3 tools/doctor.py /dev/ttyUSB0 /dev/ttyUSB1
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
- 同机双实例时，服务端和客户端的接收目录要不同；`start_server.bat` / `start_client.bat`（Linux 为 `start_server.sh` / `start_client.sh`）已自动分开配置目录，但接收目录仍建议在设置里确认。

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

1. 确认两端都是 **v1.3.9**，不是旧 exe 或旧脚本启动的旧代码；
2. 确认接收目录存在且可写，两个实例的接收目录不同；
3. 看两端日志：
   - Windows 默认：`%APPDATA%\WarmLink\logs\warmlink.log`
   - Windows 独立脚本：`%APPDATA%\WarmLink-Server\logs\warmlink.log`、`%APPDATA%\WarmLink-Client\logs\warmlink.log`
   - Ubuntu 默认：`~/.config/WarmLink/logs/warmlink.log`
   - Ubuntu 独立脚本：`~/.config/WarmLink-Server/logs/warmlink.log`、`~/.config/WarmLink-Client/logs/warmlink.log`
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
5. 同机双实例务必用 `start_server.bat` / `start_client.bat`（Linux 用 `start_server.sh` / `start_client.sh`），旧方式会让两个实例共用一个配置，角色可能被另一边覆盖。

### 5.3 doctor 显示 NO

- 检查 USB-UART 接线：桥 TX→板 RX（44），桥 RX→板 TX（43），GND 共地；
- 确认波特率 921600；
- 确认没有别的串口工具占用 COM 口 / `/dev/ttyUSB*` / `/dev/ttyACM*`（Linux 可用 `lsof /dev/ttyUSB0`）；
- 固件必须是包含 UART0 修复的版本。

### 5.4 日志位置

| 内容 | Windows | Ubuntu |
| --- | --- | --- |
| 配置 | `%APPDATA%\WarmLink\config.json`（独立脚本对应 `WarmLink-Server` / `WarmLink-Client`） | `~/.config/WarmLink/config.json`（独立脚本对应 `WarmLink-Server` / `WarmLink-Client`） |
| 日志 | 同目录下 `logs\warmlink.log` | 同目录下 `logs/warmlink.log` |
| 接收文件 | 设置页显示的目录，默认 `Downloads\WarmLink` | 设置页显示的目录，默认 XDG 下载目录下的 `WarmLink` |

### 5.5 Ubuntu 字体显示成方块 / 乱码

1. 安装中文字体：`sudo apt install fonts-noto-cjk`，或 `fonts-wqy-zenhei fonts-wqy-microhei`；
2. 关闭 WarmLink 后重新启动（字体数据库在启动时加载）；
3. 看日志是否出现 `No Chinese-capable font found`；如果出现，说明系统已安装字体里没有可用的中文黑体，按上一步安装；
4. 远程桌面最小化环境可能没有字体缓存，执行 `fc-cache -fv` 后重新登录；
5. 终端乱码时确认系统 locale 为 UTF-8（`locale` 中 `LANG` 类似 `zh_CN.UTF-8` 或 `en_US.UTF-8`），并检查日志用 UTF-8 保存。

### 5.6 Ubuntu 启动时“段错误 (核心已转储)”

1. 确认运行的是 **v1.3.9 或更高版本**（标题栏或启动日志中的版本号）；v1.3.8 的 Linux 字体枚举会在部分系统触发这个崩溃，v1.3.9 已改为调用外部 `fc-list`。
2. 安装字体与 fontconfig：`sudo apt install fontconfig fonts-noto-cjk`，然后执行 `fc-cache -fv`。
3. 如果仍崩溃，启动时已经开启 `faulthandler`，请把终端输出和 `~/.config/WarmLink/logs/warmlink.log` 最后几行发给开发者；日志会显示停在“Resolving desktop fonts / Applying theme / Main window shown”中的哪一步。

## 6. 安卓

`android/` 是原生 Android USB-OTG MVP 源码，已实现 USB CDC 连接、聊天、大模型对话，暂未实现终端和文件传输。当前开发机没有 Android SDK/JDK 17，仓库未附带 APK；用 Android Studio 打开 `android/` 构建，详见 `android/README.md`。
