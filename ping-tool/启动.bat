@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title NIKKE hosts tool

set "PY="

rem 1) prefer the bundled interpreter next to this file
if exist "%~dp0python\python.exe" set PY="%~dp0python\python.exe"
if defined PY goto run

rem 2) py launcher
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY goto trypython
goto run

rem 3) python on PATH
:trypython
where python >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY goto tryhardcoded
goto run

rem 4) common per-user install location
:tryhardcoded
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY goto nopython
goto run

:run
%PY% "%~dp0nikke_ping_tool.py"
goto end

:nopython
echo.
echo   [X] Python 3 not found.
echo       The bundled python\ folder is missing, and no system Python was found.
echo       Either restore the bundled python\ folder (recommended),
echo       or install Python 3 from https://www.python.org/downloads/
echo       and tick "Add python.exe to PATH" during setup.
echo.
pause

:end
