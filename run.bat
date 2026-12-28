@echo off
title Launching ADB SMS Manager Pro...
cd /d "%~dp0"

where pythonw >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    start "" pythonw sms_manager.pyw %*
) else (
    where python >nul 2>nul
    if %ERRORLEVEL% EQU 0 (
        start "" python sms_manager.pyw %*
    ) else (
        echo [ERROR] Python is not installed or not in PATH!
        pause
    )
)
exit /b 0
