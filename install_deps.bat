@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo 依赖安装完成。运行 start_warmlink.bat 或 python main.py。
pause
