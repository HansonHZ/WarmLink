# USB 透传独立测试

这个目录是**独立测试工具**，不修改 `firmware/WarmLink` 和 `warmlink/` 的生产代码。

测试脚本直接使用现有 WarmLink 1.0.7 固件，通过两块板子的原生 USB COM 口：

```text
PC A ── USB CDC ── ESP32-S3 A ── ESP-NOW ── ESP32-S3 B ── USB CDC ── PC B
```

它在 Host 层发送 `HOST_DATA`，在另一块板的 Host 层读取 `HOST_PEER_DATA`，逐字节校验，因此能单独判断：

- USB CDC 是否能正常枚举/收发；
- 大于 220 B 的多分片数据是否能完整过无线；
- 两个方向是否都通。

## 运行

先关闭 WarmLink 两个界面（它们会占用 COM 口），然后：

```powershell
# 只测一块板：HELLO + PING/PONG
python test_usb\test_usb_bridge.py --a COM5

# 两块板：双向 32 / 200 / 900 B 数据
python test_usb\test_usb_bridge.py --a COM5 --b COM6 --size 900 --rounds 2
```

端口以实际枚举为准。原生 USB 的 VID:PID 是 `303A:1001`。

## 本机实测结果（2026-12-10，固件 v1.0.7）

```text
COM5  = AA:BB:CC:DD:EE:02  fw 1.0.7  HELLO_ACK OK, PING/PONG OK
COM6 = AA:BB:CC:DD:EE:01  fw 1.0.7  HELLO_ACK OK, PING/PONG OK

A -> B / B -> A 32 B   PASS (~94 ms)
A -> B / B -> A 200 B  PASS (~94 ms)
A -> B / B -> A 900 B  PASS (~76 ms, 5 个无线分片)
```

早期测试中 COM6 曾无 `HELLO_ACK`，esptool no-reset 探测返回 `Staying in bootloader`，说明板子停在下载模式。松开 BOOT、按一次 RST 后恢复正常；这不是程序错误。

固件 v1.0.7 的关键修复是 `Serial.setRxBufferSize(4096)` / `Serial0.setRxBufferSize(4096)`。默认 256 B 的 RX 环形缓冲会把 256 B 以上的 Host 帧截断，导致 512 B 文件分片和 292 B LLM 请求永远到不了解析器。

> 该测试只读/发数据，不写配置、不刷固件。测试本身不修改 `firmware/WarmLink` 和 `warmlink/` 的生产代码。
