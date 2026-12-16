@echo off
setlocal
title Tokyo - A Personal Assistant
cd /d "%~dp0"
echo ========================================================
echo        Starting Tokyo Personal Assistant...
echo ========================================================
if exist "myenv\Scripts\python.exe" (
    "myenv\Scripts\python.exe" start.pyw
) else (
    python start.pyw
)
echo.
echo Tokyo launcher stopped. See launcher.log for details.
pause
