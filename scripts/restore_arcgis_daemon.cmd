@echo off
chcp 65001 >nul
setlocal
title Restore genuine ARCGIS.exe (elevated)

rem The repo path contains spaces and CJK characters, which breaks
rem Start-Process -ArgumentList quoting. Copy the script to %TEMP%
rem (no spaces, ASCII path) and run that copy instead.
set "SRC=%~dp0restore_arcgis_daemon.ps1"
set "TMPSCRIPT=%TEMP%\restore_arcgis_daemon.ps1"

if not exist "%SRC%" (
    echo ERROR: script not found: %SRC%
    pause
    exit /b 1
)

copy /y "%SRC%" "%TMPSCRIPT%" >nul
if errorlevel 1 (
    echo ERROR: could not copy script to %TMPSCRIPT%
    pause
    exit /b 1
)

echo Launching elevated session...
echo A UAC prompt will appear. Click Yes.
echo.

powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoExit','-ExecutionPolicy','Bypass','-File','%TMPSCRIPT%'"

echo.
echo If no UAC prompt appeared, run this manually in an ADMIN window:
echo   powershell -ExecutionPolicy Bypass -File "%TMPSCRIPT%"
echo.
pause
