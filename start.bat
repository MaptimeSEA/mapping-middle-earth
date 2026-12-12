@echo off
rem Open the workshop notebook in your browser: double-click this file.
cd /d "%~dp0"
if not exist ".pixi-home\bin\pixi.exe" (
    echo The workshop is not set up yet. Double-click setup.bat first.
    echo.
    pause
    exit /b 1
)
set "PIXI_HOME=%~dp0.pixi-home"
set "PIXI_CACHE_DIR=%~dp0.pixi-home\cache"
echo Opening the workshop in your browser. Leave this window open; close it when you are done.
".pixi-home\bin\pixi.exe" run lab
if errorlevel 1 pause
