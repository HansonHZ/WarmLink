# WarmLink v1.3.9 发布说明

日期：2027-01-01

## 主要修复

- **修复 Ubuntu 启动时的段错误（核心已转储）**
  - v1.3.8 在 Linux 启动阶段用 Qt 枚举全部字体并逐个探测中文字形，部分 Ubuntu 的 PyQt5 5.15 + fontconfig 组合会在此崩溃。
  - v1.3.9 改用外部 `fc-list` 选择字体：先用 `fc-list` 获取已安装字体，再用 `fc-list :lang=zh` 确认是否支持中文；启动阶段不再调用 Qt 字体数据库枚举或逐字体 `QFontMetrics` 探测。
  - 缺少 `fc-list` 时使用安全回退；没有中文字体时在日志中提示安装 `fonts-noto-cjk`。
  - 新增 `faulthandler` 与启动阶段日志（Resolving desktop fonts / Applying theme / Main window shown），若仍异常可直接定位到阶段。
- **验证**
  - 31 项单元测试通过（包含新增的 fontconfig 解析与 Linux 字体解析测试）。
  - Windows 界面冒烟测试通过；Ubuntu 真机仍需用户复测（本开发机为 Windows，无法实际启动 Linux GUI）。

## 发布资产

- `WarmLink-v1.3.9-source.zip`：已脱敏源码（与 `github-upload/` 目录一致）。
- `WarmLink-firmware-v1.0.9.zip`：ESP32-S3 固件烧录包（与 v1.3.8 相同，本次未改固件）。
- `SHA256SUMS.txt`：校验值。

## 升级建议

1. 桌面端更新到 **v1.3.9**；固件保持 **v1.0.9** 即可，无需重刷。
2. Ubuntu 执行 `sudo apt install fontconfig fonts-noto-cjk xdg-utils`，再启动 `python3 main.py`。
3. 若仍崩溃，请提供终端输出和 `~/.config/WarmLink/logs/warmlink.log` 最后几行；日志会显示具体阶段。
