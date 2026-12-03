@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist "vendor" (
  echo [ERROR] vendor directory missing. Run setup.bat first.
  pause
  exit /b 1
)
echo 美国算力情报站
echo 浏览器打开: http://127.0.0.1:8787
echo 关闭此窗口即停止服务。
echo.
python run.py
pause