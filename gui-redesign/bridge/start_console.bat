@echo off
chcp 65001 >nul
title ArcGIS 自動化 · 真機聯動測控台（桌面 GUI）
cd /d "%~dp0..\..\"

rem 桌面 GUI 啟動器：原生視窗（Edge WebView2），無需瀏覽器、無需輸入 localhost。
rem 橋接由 run_console_gui.py 自動以子行程拉起；關閉視窗即一併停止。
set "PY=C:\Users\Tong\.workbuddy-ai\binaries\python\envs\default\Scripts\python.exe"
if not exist "%PY%" set "PY=C:\Users\Tong\.workbuddy-ai\binaries\python\versions\3.13.12\python.exe"
if not exist "%PY%" set "PY=python"

echo ============================================================
echo   ArcGIS 自動化 · 真機聯動測控台（桌面 GUI）
echo   Python : %PY%
echo   停止   : 關閉測控台視窗（或本視窗 Ctrl+C）
echo ============================================================
echo.

"%PY%" -u "gui-redesign\bridge\run_console_gui.py"

echo.
echo 測控台已退出。按任意鍵關閉本視窗。
pause >nul
