# WarmLink Android

这是 WarmLink 的安卓 MVP 工程：手机通过 **USB-C OTG** 连接 ESP32-S3 的**原生 USB 口**，由两块 ESP32-S3 的 ESP-NOW 链路把聊天和模型请求转发到另一台电脑。

## 已实现

- USB Host CDC-ACM 连接（ESP32-S3 原生 USB，不是 CH340 调试口）
- WarmLink Host/App 协议帧、CRC16、HELLO 握手
- 配对码 / 信道输入，默认 `WARM-LINK` / `6`
- 面对面聊天：手机 ↔ 另一块 ESP32-S3 ↔ 电脑
- 远程大模型：手机发送 `APP_LLM_REQ`，电脑端 WarmLink 以服务端角色调用 LM Studio / Ollama，回答流式返回手机
- 在线状态、设备固件信息、错误提示

## 未实现（下一版）

- 终端字节流
- 文件/图片传输与 SHA-256 校验
- 后台常驻、通知栏进度
- CH340 / CP210x / FTDI 驱动（当前只支持 CDC-ACM）

## 构建 APK

需要：

- JDK 17
- Android Studio（推荐），或 Android SDK Platform 34 + Build-Tools 34
- Gradle 8.7+（Android Studio 自带）

步骤：

1. 用 Android Studio 打开 `android/` 目录。
2. 等待 Gradle Sync。若提示缺少 Gradle wrapper，在 Settings → Build Tools → Gradle 选择本地 Gradle 8.7+，或让 Android Studio 自动下载。
3. `Build → Build Bundle(s) / APK(s) → Build APK(s)`。
4. 生成路径：`android/app/build/outputs/apk/debug/app-debug.apk`。

命令行：

```powershell
cd android
gradle assembleDebug
```

> 本仓库的开发机没有安装 Android SDK / JDK 17，外网下载也被拦截，因此没有在这里生成可安装 APK；工程按 AGP 8.5.2 / compileSdk 34 标准编写，需在 Android Studio 中做首次构建验证。第一次构建需要联网让 Gradle 下载 Android Gradle Plugin 和 SDK 依赖。

## 使用

1. 电脑端 WarmLink 以“服务端”角色连接其中一块 ESP32-S3。
2. 手机 USB-C 接另一块 ESP32-S3 的**原生 USB 口**；如果用的是 CH340 调试口，安卓端不会识别成 CDC。
3. 打开 APK，点“连接 USB”，允许 USB 权限。
4. 配对码、信道与电脑端/固件保持一致。
5. 聊天模式直接发消息；AI 模式输入问题，电脑端需已启动 LM Studio 或 Ollama。

## 协议兼容性

- Host 帧：`A5 5A` + version/type/flags/seq/len + payload + CRC16-CCITT-FALSE
- App 帧：`WL` + version/kind/flags/id/part/parts/json_len + JSON + data
- 与桌面端 `warmlink/core/protocol.py` 和固件 `firmware/WarmLink/protocol.h` 一致
- 当前 App 的 LLM 请求不覆盖服务端 `max_tokens`，由电脑端配置决定

## 注意

- 安卓 USB Host 需要手机支持 OTG；部分厂商系统会限制后台 USB。
- 手机和电脑必须各接一块已经配对的 ESP32-S3，不能同时插同一块板。
- 目前 APK 只做前台使用，退出 App 会断开 USB。
