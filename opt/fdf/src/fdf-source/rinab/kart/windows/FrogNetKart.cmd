@echo off
rem Copyright (C) 2016-2026 Fawcett Innovations LLC
rem SPDX-License-Identifier: GPL-2.0-only
rem FrogNetKart.cmd -- FrogNet Kart on Windows (kartdemo.py with kartram.dll beside it). 2026-12-09-r1
rem Double-click it. It asks for your name and for the kart memory (the node that serves the kart Role, port 8799).
setlocal
cd /d "%~dp0"
echo FrogNet Kart for Windows (FrogNetKart.cmd 2026-12-09-r1)
where py >nul 2>nul
if errorlevel 1 (
  echo Python is not on this PC. FrogNet Kart needs Python 3 for Windows, 64-bit: https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
py -3 -c "import pygame" >nul 2>nul
if not errorlevel 1 goto have_pygame
set OK=
set /p OK=FrogNet Kart needs the pygame package, which is not installed. Install it now for this user? [Y/n] 
if /i "%OK%"=="n" exit /b 1
py -3 -m pip install --user pygame
if not errorlevel 1 goto have_pygame
echo pygame did not install.
pause
exit /b 1
:have_pygame
set NAME=
set /p NAME=Your name in the game [%USERNAME%]: 
if "%NAME%"=="" set NAME=%USERNAME%
set KART=
if exist kart-memory.txt set /p KART=<kart-memory.txt
set NEW=
set /p NEW=The kart memory, HOST:8799 [%KART%]: 
if not "%NEW%"=="" set KART=%NEW%
if not "%KART%"=="" goto have_kart
echo No kart memory was given.
pause
exit /b 1
:have_kart
>kart-memory.txt echo %KART%
py -3 kartdemo.py --name "%NAME%" --kart %KART% %*
if errorlevel 1 pause
