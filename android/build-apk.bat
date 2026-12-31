@echo off
setlocal
cd /d "%~dp0"

where gradle >nul 2>nul
if errorlevel 1 (
  echo [ERROR] gradle not found. Install Android Studio or Gradle 8.7+ and add it to PATH.
  exit /b 1
)

if not defined JAVA_HOME (
  echo [ERROR] JAVA_HOME is not set. Install JDK 17 and set JAVA_HOME.
  exit /b 1
)

call gradle assembleDebug
if errorlevel 1 exit /b 1
echo.
echo APK: %CD%\app\build\outputs\apk\debug\app-debug.apk
endlocal
