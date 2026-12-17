@echo off
rem Phase 0 check against a REAL Delinea Platform test tenant. Read-only. Needs .env (copy .env.example).
rem Contacts only the hosts in .env. Writes logs\phase0-report-<time>.md with no secrets in it.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\Setup-Python.ps1" -ProjectDir "%~dp0." -MinVersion 3.12
if errorlevel 1 (
	pause
	exit /b 1
)
py -3 "%~dp0tools\phase0_check.py" %*
pause
