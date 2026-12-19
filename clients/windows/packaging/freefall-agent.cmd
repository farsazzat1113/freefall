@echo off
rem Freefall's always-on agent: the floating icon at the top of the screen and
rem the microphone open, with no window and no terminal. Windows starts this at
rem login, and the Start menu entry can start it by hand.
rem pythonw.exe keeps a console window off the screen; -I -B are the same
rem isolation flags the other launchers use.
setlocal EnableExtensions DisableDelayedExpansion
set "HERE=%~dp0"
set "PYW=%HERE%brain\python\pythonw.exe"
set "PY=%HERE%brain\python\python.exe"
if exist "%PYW%" (
  start "" "%PYW%" -I -B -m freefall agent %*
  exit /b 0
)
if exist "%PY%" (
  start "" /min "%PY%" -I -B -m freefall agent %*
  exit /b 0
)
echo Freefall cannot start its agent: the bundled Python is missing:
echo   "%PY%"
exit /b 1
