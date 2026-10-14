@echo off
setlocal
cd /d "%~dp0"
set "XY_STAGING=%LOCALAPPDATA%\ArcGISAutomation\xy-staging"
if not exist "%XY_STAGING%" mkdir "%XY_STAGING%"
if not exist "%XY_STAGING%" (
  echo 無法建立 ASCII GIS staging 目錄：%XY_STAGING%
  pause
  exit /b 1
)
set "ARCGIS_XY_STAGING_DIR=%XY_STAGING%"
set "PY=C:\Program Files\Python39\python.exe"
if not exist "%PY%" set "PY=python"

if exist "%~dp0dist\arcgis_automation_smoke_test_gui.exe" (
    start "" "%~dp0dist\arcgis_automation_smoke_test_gui.exe"
) else (
    "%PY%" -m real_flow_gui
)
