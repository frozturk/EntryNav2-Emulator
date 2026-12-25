@echo off
rem A window with the car's buttons, for the iDrive that is running. Closing this black window ends it.
set WSLENV=
start "" cmd /c "timeout /t 2 >nul & (start "" msedge --app=http://localhost:8770 --window-size=430,850 || start "" http://localhost:8770)"
wsl.exe -d EntryNav2-Build -u root --cd "%~dp0standins" --exec python3 -B panel.py
if errorlevel 1 pause
