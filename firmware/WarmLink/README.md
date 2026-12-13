# WarmLink 固件

`WarmLink.ino` 是完整的 ESP32-S3 固件，依赖只有 Arduino-ESP32 core 自带的 Wi-Fi / ESP-NOW / Preferences。

## 编译环境

- Arduino IDE 2.x 或 1.8.x
- ESP32 开发板支持包 **3.x**（验证版本：3.3.0）
- 开发板：`ESP32S3 Dev Module`

## 必须设置

```text
USB CDC On Boot   : Enabled
USB Mode          : Hardware CDC and JTAG
Flash Size        : 按核心板（4/8/16 MB）
Upload Speed      : 921600
```

`USB CDC On Boot` 未开启时，文件开头的 `#error` 会阻止编译。

## 引脚

| 功能 | 默认引脚 | 说明 |
| --- | --- | --- |
| UART0 TX | GPIO43 | 接 USB-UART 桥的 RX |
| UART0 RX | GPIO44 | 接 USB-UART 桥的 TX |
| 原生 USB | D- / D+ | 核心板 USB 口，走内部 PHY |
| RGB LED | `RGB_BUILTIN` | 状态指示，因板而异 |

> 不同核心板的 UART0 引脚可能被板级定义改过；若你的板子不是 GPIO43/44，请改 `Serial0.begin(921600, SERIAL_8N1, 44, 43)` 中的两个引脚。注意 Arduino 的参数顺序是 **RX, TX**，不是 TX, RX。

## 配对

两块板必须：

1. 刷同一份 `WarmLink.ino`；
2. 配对码相同（默认 `WARM-LINK`）；
3. Wi-Fi 信道相同（默认 6）；
4. 都已上电，距离在 ESP-NOW 范围内。

配对码在 PC 端「设置」中修改，连接后通过 `HOST_CONFIG` 下发；固件也会持久化到 `Preferences`，掉电不丢。

## 状态灯

| 颜色/状态 | 含义 |
| --- | --- |
| 暖色呼吸 | 没有对端，等待配对/等待主机 |
| 青色常亮 | 已配对且对端在线 |
| 琥珀色 | 有收发记录但当前对端离线或出现丢包 |

具体颜色以核心板 `RGB_BUILTIN` 为准；没有 RGB 灯的板子可忽略。固件没有单独的红色错误态，初始化失败时灯不亮或保持暖色呼吸。

## 烧录

1. 只插一块板，选择下载口；
2. 上传；
3. 换另一块板，重复；
4. 两块都上电。

若一直 `Connecting...`：按住 BOOT，点一下 RST，再上传。

## 串口参数

Host 链路固定 **921600 8N1**，无流控。PC 端 WarmLink 默认也是 921600；不要只改一端。

## 协议

Host 帧与 App 帧定义见 `protocol.h`，与 `warmlink/core/protocol.py` 保持同步。修改任何一侧时，必须同时更新另一侧和 `docs/VERSION.md` 的协议表。

## 已知限制

- 固件不做应用层加密；配对码只用于分组与链路密钥派生；
- 一块板同一时间只维护一个对端；
- 文件传输由 PC 端协议负责，固件只做透明分片转发；
- 已在真实双板完成 UART0 / 原生 USB 握手、配对、聊天和文件传输验证，记录见 `docs/VERSION.md`。
