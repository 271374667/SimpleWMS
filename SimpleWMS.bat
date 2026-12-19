@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

echo 正在启动 SimpleWMS ...
echo 项目目录: %cd%
echo.

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" SimpleWMS.py
) else (
    echo 未找到 .venv，尝试使用 uv 运行...
    uv run python SimpleWMS.py
)

set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo SimpleWMS 异常退出，退出码: %EXIT_CODE%
    pause
)
endlocal & exit /b %EXIT_CODE%
