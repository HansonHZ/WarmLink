#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ -x .venv/bin/python ]; then
    PYTHON_BIN=.venv/bin/python
else
    PYTHON_BIN="${PYTHON:-python3}"
fi

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "[WarmLink] 未找到 python3，请先安装 Python 3.10+。" >&2
    exit 1
fi
if ! "$PYTHON_BIN" -c "import PyQt5, serial, requests" >/dev/null 2>&1; then
    echo "[WarmLink] 缺少依赖，请先运行 ./install_deps.sh" >&2
    echo "  Ubuntu 也可以安装系统包：sudo apt install python3-pyqt5 python3-serial python3-requests" >&2
    exit 1
fi

exec "$PYTHON_BIN" main.py
