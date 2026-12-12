@echo off
rem One-step setup for Windows: double-click this file.
rem (It runs setup.ps1 for you, without needing to change any PowerShell settings.)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
if errorlevel 1 (
    echo.
    echo Setup did not finish. Read the message above, or see "Troubleshooting" in README.md.
)
echo.
pause
