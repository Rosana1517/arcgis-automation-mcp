@echo off
setlocal enabledelayedexpansion
rem Auto-detect this machine's ArcMap python.exe (same wildcard pattern as
rem engine_router.py: C:\Python27\ArcGIS*\python.exe), so the user does not
rem have to find the path themselves.
rem Kept pure ASCII on purpose: cmd.exe + non-ASCII text in a .bat file is a
rem known landmine (silent failure, window closes with no visible error).

set FOUND=
for /d %%D in (C:\Python27\ArcGIS*) do (
    if exist "%%D\python.exe" set FOUND=%%D\python.exe
)

if "%FOUND%"=="" (
    echo Could not find C:\Python27\ArcGIS*\python.exe
    echo This machine may not have ArcMap, or it is installed elsewhere.
    echo Run manually instead: ^<your python.exe path^> raw_dataset_diagnostic.py
    pause
    exit /b 1
)

echo Using interpreter: %FOUND%
echo.
"%FOUND%" -u "%~dp0raw_dataset_diagnostic.py" %*
echo.
pause
