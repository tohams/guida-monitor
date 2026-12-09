@echo off
rem Apre Guida Monitor con un ASIAIR simulato, per provarlo senza telescopio.
cd /d "%~dp0"
if exist "GuidaMonitor.exe" (
  start "" "GuidaMonitor.exe" --sim
) else if exist "dist\GuidaMonitor.exe" (
  start "" "dist\GuidaMonitor.exe" --sim
) else (
  python app.py --sim
  if errorlevel 1 pause
)
