@echo off
setlocal
cd /d "%~dp0"
rem Dedicated profile for the client instance.
set "WARMLINK_DATA_DIR=%APPDATA%\WarmLink-Client"
set "WARMLINK_RECEIVE_DIR=%USERPROFILE%\Downloads\WarmLink-Client"
if not exist "%WARMLINK_DATA_DIR%" mkdir "%WARMLINK_DATA_DIR%"
start "" pythonw main.py
exit /b 0
