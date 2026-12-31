@echo off
set WSLENV=
wsl.exe -d EntryNav2-Build -u root --exec true >nul 2>&1 && goto tools
echo Installing Ubuntu 24.04 as "EntryNav2-Build"...
wsl.exe --install -d Ubuntu-24.04 --name EntryNav2-Build --no-launch
wsl.exe -d EntryNav2-Build -u root --exec true >nul 2>&1 && goto tools
echo.
echo Ubuntu is not ready yet. Restart Windows if it asked for that, run "wsl --update", then run this again.
pause
exit /b 1
:tools
if not exist "%~dp0vita3k\vita3k" git -C "%~dp0." submodule update --init || goto failed
wsl.exe -d EntryNav2-Build -u root --cd "%~dp0standins" --exec bash get-tools.sh || goto failed
echo.
echo Done. Next: "Copy from car.cmd", then "iDrive.cmd".
pause
exit /b 0
:failed
echo.
echo Something is missing, see above.
pause
exit /b 1
