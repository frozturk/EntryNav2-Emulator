@echo off
rem Like iDrive.cmd, with a pretend phone connected over Bluetooth. "Buttons.cmd" makes it ring.
set WSLENV=
wsl.exe -d EntryNav2-Build -u root --cd "%~dp0standins" --exec env EVO_BT=fake EVO_WINDOW=1 EVO_SECONDS=28800 bash run.sh
if errorlevel 1 pause
