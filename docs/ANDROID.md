# 安卓手机接入 WarmLink：可选方案与 MVP

> 结论：**可以接**。当前工作区已附带一个可构建的 Android USB-OTG MVP 工程：`android/`（聊天 + 远程大模型），构建说明见 [android/README.md](../android/README.md)。本机没有 Android SDK/JDK 17，因此未生成 APK。
>
> 当前固件只提供 PC 侧的 UART/USB Host 通道，手机要接入，需要在手机侧增加一种“承载方式”。下面按落地成本排序。

## 方案对比

| 方案 | 手机侧 | 需要改固件 | 传输速度 | 安装 App | 适合 |
|---|---|---|---|---|---|
| **A. 安卓原生 App + USB OTG CDC** | USB-C 转串口/直连 ESP32-S3 原生 USB | 不需要 | 高，接近有线 | 需要 | 聊天、文件、刷机调试，追求速度 |
| **B. PWA + BLE（Web Bluetooth）** | Chrome 打开网页，蓝牙连接 ESP32-S3 | 需要增加 BLE UART 服务 | 中低，约几十 KB/s | 不需要 | 聊天、轻量文件、免安装 |
| **C. PWA + ESP32 Wi-Fi AP + WebSocket** | 手机连 ESP32 的热点，浏览器访问 | 需要增加 AP/WebSocket 服务 | 高 | 不需要 | 聊天、文件，但会占用 Wi-Fi 射频 |
| D. 手机连 PC 局域网 Web 网关 | 手机浏览器访问电脑 | 需要给 PC 端加 WebSocket/HTTP | 取决于局域网 | 不需要 | 手机与电脑在同一网络，非跨网场景 |

## 推荐

### 如果优先“快、稳、文件传输”
选 **A：安卓原生 App + USB OTG CDC**。

- 手机通过 USB-C OTG 接 ESP32-S3 的原生 USB 口；
- App 用 Android `UsbManager` + CDC ACM 驱动（如 `usb-serial-for-android`）打开串口；
- 直接复用现有 `protocol.py` 的 Host/App 帧格式（1 KiB 帧、CRC16、文件分片、SHA-256）；
- **固件不用改**，因为 ESP32-S3 原生 USB 已经是一个 CDC 串口；
- 聊天、文件、终端都能做，速度接近 PC 的 USB 模式；
- 代价：需要安装 APK，Android 端要处理 USB 权限、后台断连和文件选择。

### 如果优先“免安装、发个链接就能用”
选 **B：PWA + BLE**。

- 固件增加一个 BLE UART 服务（Nordic UART 风格），手机 Chrome 通过 Web Bluetooth 连接；
- 网页做成 PWA，可添加到桌面；
- 不需要装 App，Android Chrome 支持 Web Bluetooth；
- 适合聊天、状态查看、小文件；大文件受 BLE 吞吐限制；
- 代价：要改固件；iOS/Safari 不支持 Web Bluetooth；需要 HTTPS 页面和用户手势授权。

### 不建议
- **Android Chrome 的 Web Serial**：目前 Android 版 Chrome 不提供 Web Serial，不能用网页直接开 USB 串口；
- **手机连电脑的普通 Web 页面**：只在同一局域网可用，解决不了“两台电脑不在同一网络”的原始场景。

## 若做方案 A，协议怎么复用

手机 App 作为 Host，直接发送现有 Host 帧：

```text
AA 55 | ver | type | seq | len | payload | crc16
```

- `HELLO` 获取设备信息；
- `APP_CHAT` 聊天；
- `APP_TERM` 终端字节；
- `FILE_META / FILE_DATA / FILE_END` 文件传输；
- `APP_LLM_*` 大模型请求。

手机端只需要实现 `protocol.py` 的打包/解包和文件分片，不需要改 ESP32 固件。建议先做聊天 + 文件，再加大模型。

## 若做方案 B，固件需要增加

- BLE UART 服务（RX/TX 特征值 + 通知）；
- BLE 与现有 `hostLink` 之间的双向桥接；
- 手机端 Web Bluetooth 连接、MTU 协商、分片重组；
- 网页 UI（可直接复用现有视觉风格）。

工作量明显大于方案 A，但用户体验最轻。
