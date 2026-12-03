@echo off
chcp 65001 >nul
cd /d "%~dp0.."
set PYTHONIOENCODING=utf-8
set KIND=%1
if "%KIND%"=="" set KIND=daily
if not "%KIND%"=="daily" if not "%KIND%"=="weekly" (
  echo Usage: run_report.bat [daily^|weekly]
  exit /b 2
)
python scripts\generate_report.py %KIND% >> temporary\report.log 2>&1
exit /b %errorlevel%