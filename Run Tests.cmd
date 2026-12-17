@echo off
rem Runs every test against the simulators. Offline: nothing leaves this computer.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\Setup-Python.ps1" -ProjectDir "%~dp0." -MinVersion 3.12
if errorlevel 1 (
	pause
	exit /b 1
)
cd /d "%~dp0"
py -3 -m unittest discover -s tests -p "test_*.py"
set pyResult=%errorlevel%
where node >nul 2>nul
if errorlevel 1 (
	echo Node.js not found: skipped the UI tests in tests\ui.
) else (
	node --test tests\ui\view.test.mjs
)
if not "%pyResult%"=="0" echo Python tests FAILED.
pause
