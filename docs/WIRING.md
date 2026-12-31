# ESP32-S3 接线与链路检查

WarmLink 支持两种连接方式：**USB-UART 串口** 和 **芯片原生 USB**。同一块板子只选一种，不要同时插两个数据口。

## 一、USB-UART 接线（CH340 / CH343P / CP210x / FTDI）

ESP32-S3 的 UART0 默认引脚：

| ESP32-S3 | 方向 | USB-UART 适配器 |
|---|---|---|
| GPIO43 (U0TXD) | 板 → 电脑 | RXD |
| GPIO44 (U0RXD) | 电脑 → 板 | TXD |
| GND | 共地 | GND |
| 5V | 供电 | 5V（可选） |

注意：

- 适配器逻辑电平必须是 **3.3V TTL**，不是 RS232，也不是 5V TTL。
- **TX/RX 要交叉**：适配器 TX 接 GPIO44，适配器 RX 接 GPIO43。
- **GND 必须共地**，否则能收到数据但发送不稳定。
- 如果核心板已经由 USB 供电，适配器的 5V 可以不接；只接 TX、RX、GND 三根线。
- 不要接 3.3V 引脚给适配器供电，也不要让适配器 5V 反灌 3.3V。
- 921600 波特率对杜邦线比较敏感：线尽量短（< 20 cm），GND 和信号线一起走，避免长排线、面包板转接。

## 二、芯片原生 USB 接线

- ESP32-S3 原生 USB：**GPIO20 = D+，GPIO19 = D-**，用核心板标有 **USB / OTG / Native USB** 的口，不是 UART 口。
- 必须用 **数据线**，不能是只充电的线。
- Arduino IDE 中设置 **USB CDC On Boot = Enabled**，并把 `Serial` 当原生 USB 端口使用。
- 原生 USB 不经过 CH343P，天然没有 UART 波特率问题；传文件优先用它。

### 如果是两个 Type-C 口并联到同一组 D+/D-

可以理解为“两个可选插座”，但要注意：

- **同一时间只插一个口**。两个口同时接电脑/充电器，会把两路 VBUS 并在一起，可能反灌、掉电或枚举失败。
- 每个 Type-C 座的 **CC1/CC2 都要有 5.1 kΩ 下拉到 GND**（设备端 Rd），否则部分电脑/线缆不会输出 VBUS。
- 两个座子的 D+/D- 并联会形成短 stub，USB 全速可能还能用，但高速/长线容易枚举不稳；能只保留一个座子最好。
- 如果 USB 聊天能用、文件/大模型失败，先看日志里是否有 `file chunk tx`；1.0.7 修复的是 >256 B 的 Host 帧被 256 B RX 环形缓冲截断，不是 USB 线问题。

## 三、无线部分

- 两块 ESP32-S3 必须使用相同的：
  - 配对码（默认 `WARM-LINK`）
  - 信道（默认 6）
- 两块板的天线区域不要贴金属、不要放在 USB 3 接口或显示器电源旁边。
- RSSI 优于 -70 dBm 比较稳；-56 dBm 属于很好的信号。
- 配对成功后，两块板的 MAC 应该互相指向对方；可用 `python tools/doctor.py COMx COMy` 检查。

## 四、日志位置

从 1.2.2 起，双实例分别使用独立目录：

```text
%APPDATA%\WarmLink-Server\logs\warmlink.log
%APPDATA%\WarmLink-Client\logs\warmlink.log
```

Ubuntu / Linux：

```text
~/.config/WarmLink-Server/logs/warmlink.log
~/.config/WarmLink-Client/logs/warmlink.log
```

Windows 打开方式：`Win + R`，输入 `%APPDATA%`，回车，再进入对应目录。工作区里也保留了一份便于查看的副本：

- `logs/server.log`
- `logs/client.log`

## 五、单向不通时怎么判断

如果出现“能收到对端消息，但对端收不到我发的文件 / 大模型请求”，按下面顺序排查：

1. **交换两块板**：把 COM6 和 COM5 的板子对调，看故障是否跟着板子走。
2. **换 USB-UART 适配器**：CH340 质量、3.3V/5V 电平、TX 驱动能力都会影响 921600 长帧。
3. **临时降到 460800**：两端都改，测试是否恢复。恢复则说明是信号完整性问题，不是协议问题。
4. **改用原生 USB**：如果原生 USB 正常，问题基本锁定在 UART 适配器/接线。
5. **看日志方向**：
   - 服务端有 `file offer`，客户端有 `file accept`，但服务端没有收到 accept → 客户端 → 服务端方向丢了。
   - 客户端有 `LLM request ... packed`，服务端没有 `LLM request received` → 请求没有过无线，不是 LM Studio 的问题。
6. **确认没有两个程序抢同一个串口**：一个 COM 口 / `/dev/ttyUSB*` / `/dev/ttyACM*` 只能被一个程序打开；Linux 可用 `lsof /dev/ttyUSB0` 查看占用者。

## 六、推荐连接

```text
电脑 A ── USB数据线/原生USB ── ESP32-S3 A  ))  ESP-NOW  ((  ESP32-S3 B ── USB数据线/原生USB ── 电脑 B
```

或者：

```text
电脑 A ── CH340 ── GPIO43/44 + GND ── ESP32-S3 A  ))  ESP-NOW  ((  ESP32-S3 B ── CH340 ── 电脑 B
```

两台电脑在同一局域网时，大模型也可以直接走局域网 HTTP；跨网络时才需要 ESP-NOW 透传。
