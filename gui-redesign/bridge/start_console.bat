@echo off
chcp 65001 >nul
title ArcGIS Automation - Console GUI
cd /d "%~dp0..\.."

rem ---------------------------------------------------------------
rem This launcher opens the local control console (port 8765).
rem run_console_gui.py starts the bridge, then opens a native
rem window (Edge WebView2) when available, otherwise the default
rem system browser.
rem
rem This file is intentionally PURE ASCII with CRLF line endings.
rem Reason: an earlier revision was UTF-8 with LF-only line endings
rem and Chinese text; under a cp950 console cmd.exe mis-parsed it and
rem the launcher died with exit code 1. Keep it ASCII + CRLF.
rem ---------------------------------------------------------------

set "PY=C:\Users\Tong\.workbuddy-ai\binaries\python\envs\default\Scripts\python.exe"
if not exist "%PY%" set "PY=C:\Users\Tong\.workbuddy-ai\binaries\python\versions\3.13.12\python.exe"
if not exist "%PY%" set "PY=python"

echo ============================================================
echo   ArcGIS Automation - Console GUI
echo   Python : %PY%
echo   Page   : http://localhost:8765/
echo   API    : http://localhost:8765/api/environment
echo   Stop   : close this window or press Ctrl+C
echo ============================================================
echo.

"%PY%" -u "gui-redesign\bridge\run_console_gui.py"

echo.
echo Console stopped. Press any key to close.
pause >nul
