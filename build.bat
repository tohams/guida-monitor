@echo off
rem Crea dist\GuidaMonitor.exe solo se tutte le librerie ci sono.
cd /d "%~dp0"
python -c "import win32com.client, pythoncom, numpy, PIL, smbprotocol, PyInstaller" 2>nul
if errorlevel 1 goto mancano
set ICONA=
if exist icona.ico set ICONA=--icon icona.ico
python -m PyInstaller --noconfirm --onefile --noconsole --name GuidaMonitor %ICONA% --add-data "ui;ui" --add-data "icona.ico;." --hidden-import simulatore --hidden-import stacker --hidden-import win32com.client --hidden-import pythoncom app.py
if errorlevel 1 goto errore
echo.
echo  Fatto: dist\GuidaMonitor.exe
pause
exit /b 0

:mancano
echo.
echo  Mancano delle librerie:
python -c "import importlib.util as u; [print('   -', m) for m in ['win32com', 'pythoncom', 'numpy', 'PIL', 'smbprotocol', 'PyInstaller'] if u.find_spec(m) is None]"
echo.
echo  Installale con:   python -m pip install -r requirements.txt
pause
exit /b 1

:errore
echo  Compilazione fallita.
pause
exit /b 1
