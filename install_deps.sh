#!/usr/bin/env bash
# WarmLink desktop dependencies for Linux/macOS.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "[WarmLink] 未找到 python3，请先安装 Python 3.10+。" >&2
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    if ! "$PYTHON_BIN" -m venv .venv; then
        echo "[WarmLink] 创建虚拟环境失败。Ubuntu 可先执行：" >&2
        echo "  sudo apt install python3-venv python3-pip" >&2
        exit 1
    fi
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo
echo "依赖安装完成。运行 ./start_warmlink.sh 或 .venv/bin/python main.py。"
echo "Ubuntu 如果中文显示为方框，请安装：sudo apt install fonts-noto-cjk"
