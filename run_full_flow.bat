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
set "GUI_EXE="
if exist "%~dp0dist\arcgis_automation_smoke_test_gui.exe" set "GUI_EXE=%~dp0dist\arcgis_automation_smoke_test_gui.exe"
if exist "%~dp0arcgis_automation_smoke_test_gui.exe" set "GUI_EXE=%~dp0arcgis_automation_smoke_test_gui.exe"
if "%GUI_EXE%"=="" (
  echo 找不到 GUI 執行檔。
  echo 請先執行 build_exe.ps1，或直接解壓縮 ZIP 後再執行本批次檔。
  pause
  exit /b 1
)
echo 正在啟動 GUI…
"%GUI_EXE%"
echo GUI 已關閉。
pause
endlocal
