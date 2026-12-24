@echo off
rem Real BMW iDrive in a window on this PC. Takes about 35 seconds to show the menu. Close its window to stop it.
rem Keys: arrows turn, Enter push, W A S D tilt, M menu, Backspace back, O options, 4 media
set WSLENV=
wsl.exe -d EntryNav2-Build -u root --cd "%~dp0standins" --exec env EVO_WINDOW=1 EVO_SECONDS=28800 bash run.sh
if errorlevel 1 pause
