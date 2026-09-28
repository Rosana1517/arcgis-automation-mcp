@echo off
setlocal
cd /d "%~dp0"
set "ARCGIS_TEST_MODE=1"

set "PY=C:\Program Files\Python39\python.exe"
if not exist "%PY%" set "PY=python"

if exist "%~dp0dist\arcgis_automation_smoke_test_gui.exe" (
    start "" "%~dp0dist\arcgis_automation_smoke_test_gui.exe"
) else (
    "%PY%" -m real_flow_gui
)
