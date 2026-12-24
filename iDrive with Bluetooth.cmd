@echo off
rem Like iDrive.cmd, but iDrive also gets this PC's Bluetooth, to connect a real phone. Windows has no Bluetooth meanwhile;
rem it gets it back when iDrive's window closes. Close the window with its X, so iDrive can save the phone.
set WSLENV=
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0standins\bluetooth\lend.ps1" lend || goto back
wsl.exe -d EntryNav2-Build -u root --cd "%~dp0standins" --exec env EVO_WINDOW=1 EVO_SECONDS=28800 bash run.sh
:back
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0standins\bluetooth\lend.ps1" back
if errorlevel 1 pause
timeout /t 5
