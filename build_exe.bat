@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo [WarmLink] 安装 PyInstaller（仅首次）...
python -m pip install --upgrade pyinstaller
if errorlevel 1 goto :fail

echo [WarmLink] 打包单文件 EXE...
python -m PyInstaller ^
  --noconfirm --clean --onefile --windowed ^
  --name WarmLink ^
  --icon assets\warmlink.ico ^
  --add-data "assets;assets" ^
  main.py
if errorlevel 1 goto :fail

echo.
echo 完成：dist\WarmLink.exe
echo 注意：assets 目录已随包带入；配置仍写入 %%APPDATA%%\WarmLink。
pause
exit /b 0

:fail
echo.
echo 打包失败，请查看上方错误。
pause
exit /b 1
