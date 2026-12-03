@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================
echo  US Compute Intel - setup
echo ============================================

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] python not found in PATH.
  echo Install Python 3.10+ or adjust PATH, then run this file again.
  pause
  exit /b 1
)

echo [1/3] installing dependencies into .\vendor ...
python -m pip install --upgrade pip --target vendor --quiet
python -m pip install --target vendor -r requirements.txt
if errorlevel 1 (
  echo [ERROR] dependency installation failed.
  pause
  exit /b 1
)

echo [2/3] initializing database ...
set PYTHONIOENCODING=utf-8
python scripts\init_db.py

echo [3/3] done.
echo.
echo   start server : start.bat
echo   fetch once   : python scripts\fetch_once.py
echo   daily report : python scripts\generate_report.py daily
echo.
pause