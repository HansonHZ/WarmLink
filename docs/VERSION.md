# WarmLink 版本说明

## 当前版本

| 项目 | 值 |
| --- | --- |
| 桌面端 | **v1.3.9** |
| 固件 | **v1.0.9**（协议 v1，与桌面端 1.3.9 兼容） |
| Host 协议 | **v1** |
| App 协议 | **v1** |
| 发布日期 | 2027-01-01 |
| 运行平台 | Windows 10/11 + Ubuntu 20.04+ + Python 3.10+ |
| 开发板 | ESP32-S3（Arduino core 3.3.0 验证编译） |

**v1.3.9 修复 Ubuntu 启动段错误：** 1.3.8 在 Linux 启动时调用 `QFontDatabase().families()` 并对每个字体用 `QFontMetrics.inFontUcs4()` 检查中文字形；部分分发版的 PyQt5 5.15 + fontconfig 在此路径会直接段错误（终端只显示 `段错误 (核心已转储)`）。1.3.9 改为启动时只调用外部 `fc-list`：普通列表选界面字体，`:lang=zh` 确认中文字体，**不再在 Linux 启动阶段枚举 Qt 字体数据库或逐个探测字体**；缺少 `fc-list` 时使用安全回退。新增 `faulthandler` 与启动阶段日志（字体解析/主题应用/主窗口显示），便于后续定位。版本号用于确认运行的是修复后的程序；协议和固件不变。

**v1.3.8 适配 Ubuntu / Linux：** 新增跨平台字体解析：按 Microsoft YaHei、PingFang SC、Noto Sans CJK、思源黑体、文泉驿、Droid Sans Fallback 等顺序选择，并检查实际中文字形，缺失时给出 `fonts-noto-cjk` 安装提示；等宽字体同样回退到 Ubuntu Mono / DejaVu Sans Mono / Liberation Mono。配置目录改为按平台解析（Windows `%APPDATA%`、Linux `~/.config/WarmLink`，兼容迁移旧 `~/.warmlink`），默认接收目录支持 XDG `user-dirs.dirs` 与中文 `~/下载`。打开接收目录/说明文档改用 `QDesktopServices`，失败时回退 `xdg-open` / `gio open`。新增 Linux `.sh` 安装与单实例/双实例启动脚本，doctor 支持 `/dev/ttyUSB*`、`/dev/ttyACM*`。协议和固件不变；28 项单元测试通过（含 11 项平台适配测试），Windows 界面冒烟通过。当前开发机是 Windows，Ubuntu GUI 的真机渲染仍需在 Ubuntu 上首次确认（尤其字体包与 `xdg-open`）。

**v1.3.7 增加中英文切换与关于页：** 标题栏新增 EN/中 一键切换，设置页也可选择语言；导航、按钮、设置项、链路状态、模型角色与动态对话框架全部走 `warmlink/ui/i18n.py` 的词典。新增“关于 WarmLink”对话框，介绍软件、协议与两位作者（deepseek大肥鱼、HansonHZ），并可直接打开使用说明。串口/USB/大模型协议未变，固件无需重刷。

**v1.3.6 把窗口提高到 24 片：** 1.3.5 的 12 片窗口只是试验性放大；按 1.3.4 的实测模型，固定每轮开销约 120 ms，窗口越大摊得越薄。24 片约 12.3 KB/轮，仍在固件 16384 B RX 内，72 个 ESP-NOW 分片也低于 192 深队列。桌面端和固件都要升级；UART 一轮更重，但 USB 的固定开销会被摊到约 1/4。

---

## v1.3.5 / 固件 v1.0.8

**v1.3.5 首次把流水线扩大到 12 片：** 读线程后 USB 808 KB 仍需 60 秒（约 13.5 KB/s），UART 38 秒（约 21.3 KB/s）。1.3.5 将 `WINDOW` 从 6 提到 12、每 12 片回 ACK，固件把 RX 缓冲从 4096 扩到 8192、ESP-NOW 队列从 96 扩到 192。桌面端和固件都要升级。

---

## v1.3.4 / 固件 v1.0.7

**v1.3.4 更换串口读取模型：** 1.3.3 的写合并只把 USB 808 KB 从 75 秒降到 68 秒，而 UART 为 36 秒；68 秒对应约 11.9 KB/s，正好接近“每 5 ms 只读到 64 B”的 12.8 KB/s 上限。根因不是写，而是 Windows USB CDC 一次只暴露一小块数据，Qt 5 ms 轮询每次只取一块。1.3.4 用独立阻塞读线程持续 `read()`，收到即解析、立刻发 ACK，不再受 5 ms 定时器限制；UI 定时器只负责刷新速率。桌面端两端升级即可，固件不用重刷。

---

## v1.3.3 / 固件 v1.0.7

**v1.3.3 继续降低 USB 文件传输耗时：** 1.3.2 的 4 片窗口把 UART 从 70 秒降到 35 秒，但 USB 500/808 KB 仍需 75 秒左右，说明每片一次 `write()` 的 USB CDC 调度成本仍在。1.3.3 把**文件窗口从 4 片提高到 6 片**（6 × 约 537 B ≈ 3.2 KB，仍在 4096 B RX 缓冲内），并让串口写线程把当前窗口内的多个 Host 帧合并成一次 `write()`（最多 32 帧/64 KB），USB 不再为每个 512 B 分片单独发起一次写传输；UART 同样受益。桌面端两端都升到 1.3.3，固件不用重刷。

---

## v1.3.2 / 固件 v1.0.7

**v1.3.2 针对“USB 仍比 UART 慢”继续优化：** 1.3.1 排空 RX 缓冲只解决了读取侧；实际文件传输仍是 512 B 一个分片、发一片等一个 ACK 的 stop-and-wait，Windows USB CDC 每帧的调度/ACK 延迟远高于 UART，于是每片多等几十毫秒。1.3.2 改为 **4 片流水线**（`WINDOW=4`，每 4 片回一次 progress ACK），用 2 KB 左右的在途数据摊薄每片延迟；4 片 × 3 个 ESP-NOW 分片仍在固件 96 深 TX 队列和 4096 B RX 缓冲以内。桌面端两端都要升到 1.3.2，固件不用重刷。

---

## v1.3.1 / 固件 v1.0.7

- 1.3.1 把 `SerialTransport._on_tick()` 从“每个 5 ms tick 只读一次”改为循环排空（最多 32 次），解决 Windows USB CDC 一次只暴露 64 B 时被 5 ms 节拍限制的问题。
- 实测 USB 文件传输仍明显慢于 UART，说明读取节拍只是原因之一；1.3.1 由 1.3.2 的 4 片流水线继续优化。

---

## v1.3.0 / 固件 v1.0.7 修复（2026-12-10）

- **根因**：ESP32 Arduino 的 `Serial`（USB CDC）和 `Serial0`（UART0）默认 RX 环形缓冲为 256 B。桌面端一个 512 B 文件分片封装成 Host 帧后约 530 B，LLM 请求约 292 B，都会超过 256 B；固件 `HostParser` 永远等不到完整帧，表现为“发送端反复发 part=1，接收端 0 B”。
- `setup()` 中在 `begin()` 前调用 `Serial.setRxBufferSize(4096)` 与 `Serial0.setRxBufferSize(4096)`；两路扩容后 900 B 帧可完整解析，再按 220 B 分片过 ESP-NOW。
- 保留 1.0.2 的 4 个重组槽和 1.0.1 的 6 ms 发送间隔，作为并发/队列保护，但它们不是根因。
- **独立测试**：`python test_usb\test_usb_bridge.py --a COM5 --b COM6 --size 900 --rounds 2`，双向 32/200/900 B 全部 PASS，单帧约 76–96 ms。
- 桌面端 1.3.0 不改变 Host/App 协议；旧桌面端配 1.0.7 固件也可用，但建议两端都升级。
- 编译：Arduino IDE 1.8 + ESP32 core 3.3.0（`CDCOnBoot=cdc`），Flash 918039 B（70%），全局 RAM 74556 B（22%）。

---

## 固件 v1.0.2（排查记录，未解决根因）

- **当时的误判**：以为接收端只有 1 个 `reassembly` 槽，文件分片或 LLM 请求会在心跳/聊天消息到达时被覆盖。4 槽改动保留，但后续 1.0.3/1.0.4/1.0.5 实测仍失败，证明它不是根因。
- 改为 **4 个并发重组槽**，按 `session + msg_id + total_len` 匹配；这是有价值的健壮性改动，但不是 256 B 截断问题的解。
- 1.0.1 的 6 ms 发送间隔保留，用于降低 TX 队列压力。
- 协议、帧格式、配对码不变；刷完两端状态栏应显示 `fw: 1.0.2`。
- Arduino IDE 1.8 + ESP32 core 3.3.0（`CDCOnBoot=cdc`）编译通过：Flash 912655 B（69%），全局 RAM 74024 B（22%）。

---

## 固件 v1.0.1（已被 1.0.2 取代）

- 曾把 ESP-NOW 分片发送间隔从 2 ms 放宽到 6 ms。该调整降低了发送队列压力，但不是根因（根因是 256 B RX 缓冲截断，见 1.0.7）。
- 仅保留作历史记录，**不要再用 1.0.1 验证多分片传输**。

---

## v1.2.4 修复

- 修复 1.2.3 仍出现的“双方都显示接收中、实际 0 B”：收到 `FILE_ACCEPT` 后**立即启动第一个文件分片**，不再只依赖 25 ms 的 session ticker；UI 繁忙或首次 ticker 延迟时不会停在等待状态。
- 收到接收端 `progress` ACK 后同样立即继续发送，避免 stop-and-wait 在确认边界停住。
- 新增 `file chunk tx/rx` 日志（首片及每 64 片），可直接判断是“发送端没发”还是“无线电没送到”。
- 新增回归测试：accept 必须同步触发第一片；测试总数 **17 项**，全部通过。
- 1.2.3 的 accept 三连发、可靠重传、分片超时重传全部保留。

- 文件 accept 改为**连续发送 3 份**（0 / 140 / 420 ms），并忽略迟到的重复 accept，避免首份 accept 丢失后发送端一直停在 0 B。
- 发送端在 1.5 s 内没收到分片 ACK 时，**重发第一个未确认分片**，不再永久卡在某一帧。
- 日志新增每个 App 帧的方向、kind、frame_id、字节数和可靠标志；文件 ACK 记录 `file ack tx/rx`，便于判断丢在哪一段。
- 全部 **16 项**测试通过。

---

## v1.2.2 修复

- USB/串口文件 0 B：把文件发送从 24 片窗口改成 **stop-and-wait**（一次 1 片、每片确认、1.5 s 超时重传），避开固件 6 槽 peerQueue 与单槽重组在高并发下丢帧的问题。
- 接收端增加到 10 秒空闲回收：上一次传输只收到 offer、没收到分片时会自动释放，不再让后续文件一直显示“对端未响应”。
- 接收端 accept ACK 改为可靠消息（需要 APP_ACK），首次 accept 丢失后会立即重传；重复 `FILE_BEGIN` 继续补发 accept。
- 大模型请求超过 1024 B：`_send_app` 不再把 `APP_LLM_REQ` 的 `ValueError` 静默吞掉；界面会提示“请求过长”，并保留最新问题做压缩回退。
- 客户端发送 LLM 请求后增加 20 秒看门狗：服务端没有回 `START` 时提示检查对端角色、模型服务和日志，不再无限显示“模型在处理”。
- 服务端日志新增 `LLM request received` 与打包字节数，便于确认请求是否到达 LM Studio/Ollama 之前的环节。
- 新增 `start_server.bat` / `start_client.bat`：同机双实例使用独立 `WARMLINK_DATA_DIR`，避免配置和日志互相覆盖。
- 全量 **16 项**单元测试通过（无硬件）。

---

## v1.2.1 修复

- 长对话发送 `app frame too large: 1555 > 1024`：LLM 请求改为 zlib 压缩后装入单个 App 帧；压缩后仍超限时自动丢弃最旧历史并保留 system 与最新问题，不再弹未处理异常。
- USB 透传文件一直 0 B / “传输超时，对端未响应”：接收端收到重复的 `FILE_BEGIN` 时重新发送 accept ACK（之前会直接忽略），避免首个 ACK 丢失后双方永久等待。
- 所有 App 帧构造失败改为界面提示，不再触发全局未处理异常对话框。
- 新增回归测试：重复 FILE_BEGIN 重发 ACK、长上下文压缩后仍保留最新问题；测试总数 16。

---

## v1.2.0 新增

### 模型能力由服务端说了算

- 修复客户端缓存的 `max_tokens=1024` 覆盖服务端设置的问题：`_run_request` 现在只使用服务端 `LLMManager.max_tokens`；
- 设置页「回复上限」范围扩到 64–131072，新增「回复超时」10–1800 秒；
- 服务端通过 presence 和模型列表 ACK 附带 `model / max_tokens / timeout_sec`，客户端聊天页自动更新模型名、上限和超时；
- 客户端设置页在客户端角色下把这两项显示为「由服务端决定」，不再显示会误导的 1024；
- 服务端设置页新增 1K / 2K / 4K / 8K / 16K / 32K 快捷上限按钮，并明确提示“保存后同步到客户端”；
- 注意：这里的“回复上限”是单次输出上限；模型真正的上下文窗口由 LM Studio / Ollama 加载模型时决定，客户端无法远程修改。

### 安卓 MVP 工程

- 新增 `android/` 原生 Android USB-OTG 工程：手机通过 USB-C 接 ESP32-S3 原生 USB，走现有 Host/App 协议；
- 已实现 USB CDC 连接、HELLO、presence、聊天、远程大模型请求与流式回答；
- 暂未实现终端和文件传输；当前开发机没有 Android SDK/JDK 17，未生成 APK，构建方法见 `android/README.md`。

### 串口/文件吞吐

- 串口写从 Qt 主线程移到独立写线程，避免 921600 下一批 8 KB 阻塞读/ACK 约 80 ms；
- 文件窗口从 16 片提高到 24 片，每 12 片确认，传输 tick 从 40 ms 缩短到 25 ms；
- 协议与 512 B 分片保持不变，旧对端仍兼容；实际速度受 ESP-NOW 距离、信道、串口桥和干扰影响，需双板实测。

### 测试

- 新增服务端 token 权威性、超时参数、串口写线程测试；
- 全量 **14 项**单元测试通过（无硬件）。

---

## v1.1.0 新增

### 视觉问答

- 聊天输入框新增「＋ 图片」，支持 PNG/JPG/WebP；最长边压到 768 px、JPEG 质量 72 后经文件通道发送；
- 服务端收到图片后读取本地文件，按 OpenAI 多模态 `image_url`（base64 data URL）附在最后一条 user 消息上；
- 支持 LM Studio / Ollama 中 `qwen2.5-vl`、`llava` 等视觉模型；
- 图片传输显示百分比，失败自动回退并提示，不阻塞后续文本对话；
- 图片只随当次请求发送，历史保留「（图片）」占位。

### 模型列表

- 设置页「默认模型」改为可编辑下拉框，新增「获取列表」读取 `/v1/models`；
- 客户端聊天页「刷新」由服务端转发模型列表，解决“设置改了模型、聊天页不更新”的问题；
- 保存模型后聊天页保留用户选择，不再被列表第一项覆盖。

### 界面

- 右侧「本机角色 / 通道状态 / 使用建议」改为可滚动栏，修复窗口较矮时文字堆叠；
- 正文字号整体下调约 1pt，聊天、设置、卡片更紧凑；
- 新增图片预览条、缩略图气泡、传输进度提示。

### 测试

- 新增 `tests/test_vision_models.py`：OpenAI 多模态 payload、无 user 消息补建、`/v1/models` 解析；
- 全量 12 项单元测试通过（无硬件）；视觉链路的真实传输需两块核心板实测。

---

## v1.0.0 新增

### 2026-12-08 启动热修

- `.bat` 统一为 CRLF + `chcp 65001`，修复双击时报 `'level'`、`'on'`、`'yQt5'` 不是命令的问题；
- 补齐 `Config.directory`，修复 `WarmLink 1.0.0 starting` 之前就抛 `AttributeError`；
- 日志目录不可写时自动回退 `%TEMP%\WarmLink\logs`，配置保存失败不再阻塞启动。

### 2026-12-08 配对诊断与状态语义

- **修复 UART0 引脚顺序写反**：`Serial0.begin(921600, SERIAL_8N1, 43, 44)` 把 RX/TX 对调了，正确顺序是 `Serial0.begin(921600, SERIAL_8N1, 44, 43)`（RX=GPIO44，TX=GPIO43）；这是“烧录正常、App 连上却一直等设备”的根因；
- 未收到固件 `HOST_HELLO_ACK` 时，界面显示 `等待设备`，不再把“串口已打开”显示成 `已连接`；
- 顶栏状态细分为 `等待设备` / `设备就绪` / `等待配对` / `已配对 · 在线`，并新增日志判断依据；
- 修复修改信道后 ESP-NOW 广播 peer 仍停在旧信道、导致发现帧发不出去的问题（固件需重烧）；
- 启动时先把 HostLink 拉起，ESP-NOW 初始化失败也能向 App 报错，不再静默失联；
- 新增 `tools/doctor.py`，可在关闭两个界面后直接验证 COM 口是否收到固件握手；
- `docs/USAGE.md` 补充“端口打开 ≠ 设备就绪”的排查步骤。

### 三种工作模式

1. **串口透传**：PC ↔ USB-UART 桥 ↔ ESP32-S3 ↔ ESP-NOW ↔ ESP32-S3 ↔ USB-UART 桥 ↔ PC；
2. **USB 透传**：PC ↔ ESP32-S3 原生 USB CDC ↔ ESP-NOW ↔ 对端；
3. **无线大模型**：客户端 PC 通过 ESP-NOW 把提示词送到服务端 PC，服务端调用 LM Studio / Ollama 的 OpenAI 兼容接口，流式返回。

### 桌面端

- PyQt5 暖色界面：奶油底、珊瑚橙主色、青绿在线态、紫色模型态；
- 侧栏模式导航、顶栏端口选择/连接、底栏链路与吞吐状态；
- 聊天：UTF-8 文本、时间戳、送达、昵称、RSSI、延迟；
- 终端：UTF-8 / HEX、自动回车、自动滚动、清空、本页统计；
- 文件：拖拽/选择、多文件、进度、速度、ETA、取消/停止、SHA-256、临时文件落盘；
- 大模型：服务端/客户端角色、模型刷新、温度、tokens 上限、系统提示、流式输出、停止生成、清空对话；
- 设置：端口、波特率、昵称、配对码、信道、接收目录、模型参数，JSON 持久化；
- 日志：滚动日志 + 未捕获异常兜底；
- 配置与日志目录自动创建，端口扫描失败不阻塞启动。

### 固件

- 同时监听 `Serial`（原生 USB CDC）与 `Serial0`（UART0，921600 8N1，GPIO43/44）；
- `active_` 端口跟随最后一帧来源，回复只回该端口；
- ESP-NOW 点对点，固定 220 B 无线分片、最多 8 片、26 B 无线头；
- 配对码经 FNV-1a 生成 `pair_hash` 与链路密钥（LMK），过滤异组设备；
- 心跳、LED 状态、`HOST_EVENT`/`HOST_ERROR` 事件；
- 无第三方库依赖，单文件 `.ino` + `protocol.h`。

### 可靠性

- Host 帧：`A5 5A` 魔数、长度、CRC-16/CCITT-FALSE，解析器可在噪声中重新同步；
- App 帧：`WL` 魔数、`frame_id`、`part/parts` 分片、JSON + 二进制；
- 可靠消息（聊天/LLM/文件控制）带 ACK，0.8–0.9 秒超时重发，最多 6 次；
- 文件：512 B 分片、16 片滑窗、每 8 片确认、累计 ACK、SHA-256 整体校验；
- BEGIN 超时自动重发，避免单次丢包导致整个传输卡死；
- 接收端先写 `.warmlink-part`，校验通过后原子改名；文件名做跨平台净化，防路径穿越；
- LLM 流式增量带 `part` 序号；界面按到达顺序追加（串口链路保序）；服务端在分片间检查取消标记。

---

## 协议速查

### Host 帧（PC ↔ ESP32-S3）

```text
A5 5A | ver(1) | type(1) | flags(1) | seq(2 LE) | len(2 LE) | payload(len) | crc16(2 LE)
```

- `crc16` 覆盖 `ver..payload`，初值 `0xFFFF`，多项式 `0x1021`；
- `HOST_MAX_PAYLOAD = 1024`，最大帧 `1035` 字节；
- 类型：`HELLO 0x01`、`HELLO_ACK 0x02`、`CONFIG 0x03`、`CONFIG_ACK 0x04`、`DATA 0x10`、`PEER_DATA 0x11`、`CONTROL 0x20`、`CONTROL_ACK 0x21`、`PING 0x30`、`PONG 0x31`、`EVENT 0x40`、`ERROR 0x41`；
- `DATA/PEER_DATA` 的 payload 是完整 App 帧。

### App 帧（PC ↔ PC）

```text
57 4C ("WL") | ver(1) | kind(1) | flags(1) | frame_id(4 LE) | part(2 LE) | parts(2 LE) | json_len(2 LE) | json | data
```

- `APP_MAX_SIZE = 1024`；
- kind：chat 1、term 2、file_begin 3、file_chunk 4、file_end 5、file_ack 6、file_cancel 7、llm_req 8、llm_start 9、llm_delta 10、llm_done 11、llm_error 12、llm_cancel 13、ack 14、ping 15、pong 16、presence 17、llm_models 18、llm_models_ack 19、notice 20；
- flags：`ACK 0x01`、`HEX 0x02`、`FINAL 0x04`。

### 无线分片

```text
RadioHeader(26 B) | chunk(<=220 B)
```

- 无线头含 `magic/version/type/flags/transfer_id/frame_id/part/parts/payload_len/crc`；
- 接收端按 `frame_id + part` 重组，超时或丢片由上层重传。

---

## 本版修复记录（开发期）

| 问题 | 修复 |
| --- | --- |
| App 帧 `part/parts` 永远为 0，文件只能收到第 0 片 | `_send_frame` 与 `_send_app` 全链路传递分片号 |
| Windows 文件名净化把 `a:b?.zip` 截成 `b_.zip` | 按 `/`、`\` 取 basename，再替换非法字符 |
| 文件 BEGIN 丢包后传输卡死 | BEGIN 超时重发，收到 accept 后清零重试计数 |
| offscreen 截图中文全部空白 | 设置 `QT_QPA_FONTDIR=C:\Windows\Fonts` |
| 设置页角色切换后仍可测试本地服务 | 客户端角色禁用测试按钮 |
| 接收文件不能中途停止 | 接收卡增加“停止” |
| 终端说明暗示虚拟 COM 口 | 明确为应用层字节流，不承诺刷机映射 |

---

## 验证状态

以下为仓库内可复现的验证；真实双板已完成 UART0 握手、ESP-NOW 配对和聊天，文件/视觉/大模型按实际环境继续验收：

| 项目 | 状态 |
| --- | --- |
| `python -m unittest discover -s tests -v` | ✅ 14 tests OK |
| `python -m compileall -q warmlink tests` | ✅ |
| 桌面端导入与 offscreen 界面冒烟 | ✅ 7 张截图生成 |
| 固件单文件对象编译（ESP32-S3 core 3.3.0） | ✅ 生成 `.o`（构建目录已清理） |
| 固件完整链接 / 烧录 | ✅ 用户已用 Arduino IDE 烧录并握手 |
| 两块真实核心板 ESP-NOW 互通 | ✅ 已握手/配对（doctor 实测） |
| 串口文件吞吐实测 | ⚠️ 待 v1.2.0 写线程上线后复测 |
| 真实 LM Studio / Ollama 流式对话 | ⚠️ 未完成（仅解析单元测试） |
| 大文件弱网压力测试 | ⚠️ 未完成 |

首次拿到硬件时，请按 `docs/USAGE.md` 的“排错”从端口、固件、配对码、信道四项开始，不要一上来就传大文件。

---

## 已知限制

1. **不是虚拟 COM**：终端是 App 层字节流；Arduino IDE / esptool 刷机要直接连核心板。
2. **无断点续传**：文件传输中断后需重发；接收端 `.warmlink-part` 可手动清理。
3. **无多对多**：一块板同一时间只服务一个对端；配对码相同的设备会互相发现，但设计面向一对一。
4. **无应用层认证/加密**：配对码用于分组和密钥派生，但不构成企业级安全边界；敏感环境请自行评估。
5. **吞吐受限 / 单文件 32 MB 上限**：ESP-NOW 有效载荷小，文件吞吐受距离/干扰/信道影响；协议 `part` 为 16 位，单文件超过 32 MB 会被拒绝，不适合传超大镜像。
6. **LLM 依赖外部服务**：LM Studio/Ollama 的模型加载、显存、API 兼容性由用户环境决定。
7. **Windows 优先**：代码含 `os.startfile` 等 Windows 分支；macOS/Linux 需自行适配打开目录与字体。

---

## 后续计划

- v1.1：真实双板联调、RSSI/丢包统计、文件断点续传；
- v1.2：可选 AES-GCM 应用层加密、配对码二维码；
- v1.3：虚拟 COM 桥（需 com0com 等驱动，单独安装包）；
- 长期：macOS/Linux 打包、CLI 无界面模式、模型侧工具调用。

---

## 升级与兼容

- 升级桌面端：替换 `warmlink/` 与 `main.py`，保留 `%APPDATA%\WarmLink\config.json`；新增字段会自动补默认值。
- 升级固件：两端必须刷同一版本；当前版本未实现 Host 协议协商，混用旧固件可能出现握手字段不识别。
- 回滚：保留上一版固件 `.bin` 与桌面端压缩包；配置格式向后兼容，但降级可能忽略新字段。
