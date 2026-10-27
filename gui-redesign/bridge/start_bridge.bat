@echo off
chcp 65001 >nul
title ArcGIS 自動化 · 真機聯動橋接（ArcMap 10.4.1）
cd /d "%~dp0..\.."

set "PY=C:\Users\Tong\.workbuddy-ai\binaries\python\versions\3.13.12\python.exe"
if not exist "%PY%" set "PY=python"

echo ============================================================
echo   ArcGIS 自動化 · 真機聯動橋接
echo   Python : %PY%
echo   頁面   : http://localhost:8765/
echo   API    : http://localhost:8765/api/runs
echo   停止   : 關閉此視窗或按 Ctrl+C
echo ============================================================
echo.

"%PY%" "gui-redesign\bridge\run_bridge.py"

echo.
echo 橋接服務已停止。按任意鍵關閉此視窗。
pause >nul
