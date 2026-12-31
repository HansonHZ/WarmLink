# WarmLink v1.3.8 发布说明

日期：2027-01-01

## 主要更新

- **Ubuntu / Linux 桌面适配**
  - 字体按平台选择并自动回退：中文使用 Noto Sans CJK / 文泉驿 / Droid Sans Fallback，等宽字符使用 DejaVu Sans Mono / Liberation Mono / Ubuntu Mono。
  - 配置目录改用 `XDG_CONFIG_HOME`（默认 `~/.config/WarmLink*`），可迁移旧 `~/.warmlink/config.json`。
  - 默认接收目录改用 XDG Downloads、Pictures 或主目录；Windows 绝对路径在 Linux 上不会被误用。
  - “打开文件夹 / 用户说明”优先用 `xdg-open`，失败回退 `gio open`；不会调用 Windows 的 `os.startfile`。
  - 新增 Linux 安装/启动脚本：`install_deps.sh`、`start_warmlink.sh`、`start_server.sh`、`start_client.sh`。
  - 串口列表同时支持 `/dev/ttyUSB*`、`/dev/ttyACM*`（需要 `dialout` 权限）。
  - 新增 11 项平台适配测试；Windows 和 Linux 路径逻辑均覆盖。

- **与 v1.3.7 相比的其他修复**
  - 固件 v1.0.9：ESP-NOW 多片重组、可靠的 Host/App 帧、24 片发送窗口与队列扩容，修复大文件、USB 传输和大模型请求丢失/卡死。
  - 桌面端 1.3.2+：文件窗口发送与接收批处理、LLM 可靠请求错误回传、USB 原生 CDC 读缓冲适配。
  - 中文 / English 一键切换、关于页（作者：deepseek大肥鱼、HansonHZ）、视觉模型图片问答。

## 发布资产

- `WarmLink-v1.3.8-source.zip`：已脱敏源码（与仓库 v1.3.8 标签一致）。
- `WarmLink-firmware-v1.0.9.zip`：ESP32-S3 固件烧录包（与 v1.0.9 固件源码对应；未改动）。
- `SHA256SUMS.txt`：以上资产与源码包的校验值。
- 仓库同时包含桌面端源码、测试、Android 源码与相关工具脚本。

## 测试与限制

- Windows 11 开发机：`python -m unittest discover -s tests` 28 项全部通过；UI 冒烟测试通过。
- Ubuntu 真机：尚未在本次发布环境实际启动 GUI；字体、XDG 目录、命令调用与脚本逻辑已做单元测试。首次在 Ubuntu 运行前请安装 `fonts-noto-cjk`、`xdg-utils`，并把自己的用户加入 `dialout` 组。
- Android 仅提供源码工程（`android/`），本次没有预编译 APK。
- Windows 直接运行使用 Python + PyQt5；也可用 `build_exe.bat` 在本机 PyInstaller 打包。

## 升级建议

1. 两块 ESP32-S3 都刷入 **v1.0.9 固件**（旧固件会出现传输/对话卡死）。
2. 桌面端使用 v1.3.8。
3. Ubuntu 上确认 `python3 -m venv`、`pip install -r requirements.txt`，首次运行前 `chmod +x *.sh`。
