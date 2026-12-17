@echo off
rem Finds Python 3.12 or newer (installs it for this user if missing). The tools use the standard library only.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\Setup-Python.ps1" -ProjectDir "%~dp0." -MinVersion 3.12
if errorlevel 1 pause
