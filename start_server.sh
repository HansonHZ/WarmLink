#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ -x .venv/bin/python ]; then PYTHON_BIN=.venv/bin/python; else PYTHON_BIN="${PYTHON:-python3}"; fi
if ! "$PYTHON_BIN" -c "import PyQt5, serial, requests" >/dev/null 2>&1; then
    echo "[WarmLink] 缺少依赖，请先运行 ./install_deps.sh" >&2
    exit 1
fi

# Independent profile so a server and client can run on the same PC.
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
DOWNLOAD_DIR="$(xdg-user-dir DOWNLOAD 2>/dev/null || true)"
if [ -z "$DOWNLOAD_DIR" ] || [ "$DOWNLOAD_DIR" = "$HOME" ]; then
    DOWNLOAD_DIR="$HOME/Downloads"
fi
export WARMLINK_DATA_DIR="${WARMLINK_DATA_DIR:-$CONFIG_HOME/WarmLink-Server}"
export WARMLINK_RECEIVE_DIR="${WARMLINK_RECEIVE_DIR:-$DOWNLOAD_DIR/WarmLink-Server}"
mkdir -p "$WARMLINK_DATA_DIR" "$WARMLINK_RECEIVE_DIR"
exec "$PYTHON_BIN" main.py
