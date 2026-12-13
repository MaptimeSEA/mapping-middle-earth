@echo off
rem One-step setup for Windows: double-click this file.
rem (It runs setup.ps1 for you, without needing to change any PowerShell settings.)
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo.
    echo Setup did not finish. Read the message above, or see "Troubleshooting" in README.md.
)
echo.
pause
rem Tell whatever ran this file whether setup worked: 0 means it did.
exit /b %RESULT%
