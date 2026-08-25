@echo off
setlocal enabledelayedexpansion
rem 自動找這台機器上 ArcMap 內建的 python.exe（跟 engine_router.py 用的萬用字元
rem 樣式一致：C:\Python27\ArcGIS*\python.exe），不用使用者自己去找路徑。

set FOUND=
for /d %%D in (C:\Python27\ArcGIS*) do (
    if exist "%%D\python.exe" set FOUND=%%D\python.exe
)

if "%FOUND%"=="" (
    echo 找不到 C:\Python27\ArcGIS*\python.exe，這台機器可能沒裝 ArcMap，或裝在別的路徑。
    echo 請手動執行：^<你的 python.exe 路徑^> raw_dataset_diagnostic.py
    pause
    exit /b 1
)

echo 使用直譯器：%FOUND%
echo.
"%FOUND%" -u "%~dp0raw_dataset_diagnostic.py" %*
echo.
pause
