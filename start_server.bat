@echo off
setlocal
cd /d "%~dp0"
rem Dedicated profile for the model host. This avoids sharing config/logs
rem with the client instance when both run on one PC.
set "WARMLINK_DATA_DIR=%APPDATA%\WarmLink-Server"
set "WARMLINK_RECEIVE_DIR=%USERPROFILE%\Downloads\WarmLink-Server"
if not exist "%WARMLINK_DATA_DIR%" mkdir "%WARMLINK_DATA_DIR%"
start "" pythonw main.py
exit /b 0
