# 公开版本脱敏说明

本仓库与发布资产从开发工作区导出时已经检查，不包含以下内容：

- 本机登录凭据、API Key、GitHub Token、私钥或 `.pem` / `.key` 文件；
- 本地日志、运行配置 `config.json`、数据库、缓存、`release-audit/` 临时目录；
- 可执行产物（Windows `.exe`、Android `.apk/.aab`、固件 `.bin` 的构建中间物）、`.zip` 压缩包；
- 开发机真实串口号、真实 MAC 地址、个人邮箱和用户目录路径。

## 示例值的脱敏规则

公开示例统一使用以下演示值：

| 类型 | 公开示例值 |
| --- | --- |
| 串口 | `COM5`、`COM6`（Linux 为 `/dev/ttyUSB*`、`/dev/ttyACM*`） |
| 核心板 MAC | `AA:BB:CC:DD:EE:01`、`AA:BB:CC:DD:EE:02` |
| 接收目录示例 | `C:\Users\demo\Downloads\WarmLink`（Linux 为 `~/Downloads/WarmLink`） |
| 关于页联系信息 | `HansonHZ@users.noreply.github.com` |

截图与测试示例均为演示数据；运行程序后出现的 COM 口、MAC 地址、下载目录来自用户自己的电脑，只保存在本机日志/配置中，不会上传。

发布前已用脚本扫描常见 Token/私钥/邮箱/真实 MAC/绝对路径模式，并人工检查了 11 张界面截图。固件二进制 zip 也检查过文档，不含上述识别信息。

> 注意：开发工作区根目录下 `dist/` 中的历史源码包是未脱敏的开发包；对外请使用 GitHub Release 中的 `WarmLink-v1.3.8-source.zip` 或本仓库源码。
