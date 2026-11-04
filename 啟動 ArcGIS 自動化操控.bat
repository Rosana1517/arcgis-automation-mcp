@echo off
setlocal
cd /d "%~dp0"

rem D-ROADMAP-01：tkinter 桌面入口已移除。正式介面為「網頁測控台」，
rem 本啟動器改為直接開啟它（檔名保留，讓熟悉的捷徑仍可用）。
echo.
echo ============================================================
echo  tkinter 桌面入口已移除（D-ROADMAP-01）。
echo  正式介面為「網頁測控台」，正在為你開啟...
echo  （如未自動開啟，請雙擊 gui-redesign\bridge\start_console.bat）
echo ============================================================
echo.

if exist "%~dp0gui-redesign\bridge\start_console.bat" (
    call "%~dp0gui-redesign\bridge\start_console.bat"
) else (
    echo 找不到 gui-redesign\bridge\start_console.bat，請確認安裝完整。
    pause
    exit /b 1
)
endlocal
