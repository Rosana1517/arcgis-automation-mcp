@echo off
chcp 65001 >nul
title ArcGIS Automation - DEV MODE (QGIS engine, no ArcGIS license needed)
cd /d "%~dp0..\.."

set "PY=C:/Users/Tong/.workbuddy-ai/binaries/python/versions/3.13.12/python.exe"
if not exist "%PY%" set "PY=python"

rem DEV MODE: default engine is QGIS, so nothing here needs the ArcMap arcpy license.
rem QGIS install root comes from qgis_root.txt at repo root (loaded by bridge/service.py).
set "ARCGIS_BRIDGE_ENGINE=qgis"

echo ============================================================
echo   DEV MODE - QGIS engine
echo   Python : %PY%
echo   Page   : http://localhost:8765/
echo   API    : http://localhost:8765/api/environment
echo   Stop   : close this window or press Ctrl+C
echo ------------------------------------------------------------
echo   No ArcGIS real-machine validation happens in this mode.
echo   The ArcMap engine reports "unavailable" on purpose
echo   (license not ready) - that is expected, not a bug.
echo   Run tests/realmachine_*.py once a legitimate license is in place.
echo ============================================================
echo.

"%PY%" "gui-redesign\bridge\run_bridge.py"

echo.
echo Bridge stopped. Press any key to close.
pause >nul
