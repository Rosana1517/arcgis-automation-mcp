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

echo.
echo ============================================================
echo  [已棄用 DEPRECATED] 此 tkinter 桌面入口已標記棄用，功能較少。
echo  建議改用「網頁測控台」（完整功能）：
echo    雙擊  gui-redesign\bridge\start_console.bat
echo  決策 D-ROADMAP-01，詳見 ROADMAP.md 第 4 節。
echo ============================================================
echo.

if exist "%~dp0dist\arcgis_automation_smoke_test_gui.exe" (
    start "" "%~dp0dist\arcgis_automation_smoke_test_gui.exe"
) else (
    "%PY%" -m real_flow_gui
)
