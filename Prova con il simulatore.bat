@echo off
rem Apre Guida Monitor con un ASIAIR simulato, per provarlo senza telescopio.
cd /d "%~dp0"
if exist "GuidaMonitor2.exe" (
  start "" "GuidaMonitor2.exe" --sim
) else if exist "dist\GuidaMonitor2.exe" (
  start "" "dist\GuidaMonitor2.exe" --sim
) else (
  python app.py --sim
  if errorlevel 1 pause
)
