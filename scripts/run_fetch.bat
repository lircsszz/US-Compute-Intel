@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
python scripts\fetch_once.py >> temporary\fetch.log 2>&1
exit /b %errorlevel%