@echo off
setlocal
cd /d "%~dp0"
set "ARCGIS_TEST_MODE=1"
start "" "%~dp0dist\arcgis_automation_smoke_test_gui.exe"
endlocal
