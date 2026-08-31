@echo off
setlocal
cd /d "%~dp0"
set "GUI_EXE="
if exist "%~dp0dist\arcgis_automation_smoke_test_gui.exe" set "GUI_EXE=%~dp0dist\arcgis_automation_smoke_test_gui.exe"
if exist "%~dp0arcgis_automation_smoke_test_gui.exe" set "GUI_EXE=%~dp0arcgis_automation_smoke_test_gui.exe"
if "%GUI_EXE%"=="" (
  echo 找不到 GUI 執行檔。
  echo 請先執行 build_exe.ps1，或直接解壓縮 ZIP 後再執行本批次檔。
  pause
  exit /b 1
)
set "ARCGIS_TEST_MODE=1"
"%GUI_EXE%"
if errorlevel 1 (
  echo GUI 執行檔已結束，錯誤碼：%errorlevel%
  echo 請保留此視窗內容以便檢查，不要直接關閉。
  pause
)
endlocal
