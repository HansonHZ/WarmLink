@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [WarmLink] 未找到 python，请先安装 Python 3.10+ 并加入 PATH。
    pause
    exit /b 1
)

python -c "import PyQt5, serial, requests" >nul 2>nul
if errorlevel 1 (
    echo [WarmLink] 正在安装依赖 ...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [WarmLink] 依赖安装失败，请检查网络或手动运行：
        echo     python -m pip install -r requirements.txt
        pause
        exit /b 1
    )
)

start "" pythonw main.py
exit /b 0
