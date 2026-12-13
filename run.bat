@echo off
rem Starts the scanner with the project's own Python. Extra arguments are passed through,
rem e.g.  run.bat --unique
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The scanner isn't installed yet. Double-click install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" scanner.py %*
if errorlevel 1 pause
