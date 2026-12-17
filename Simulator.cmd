@echo off
rem Starts the simulated Delinea Platform and vault on this computer (127.0.0.1 only) for a manual demo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\Setup-Python.ps1" -ProjectDir "%~dp0." -MinVersion 3.12
if errorlevel 1 (
	pause
	exit /b 1
)
py -3 "%~dp0mock\mock_delinea.py"
pause
