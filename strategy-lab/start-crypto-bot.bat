@echo off
rem Double-click to paper-trade the crypto edge on your Alpaca PAPER account. Leave the window open: it trades once a day
rem just after 00:00 UTC. Close the window to stop. Paper only: it refuses any account that is not a paper account.
cd /d "%~dp0"
title Crypto edge paper bot (close this window to stop)
set PYEXE=
where py >nul 2>nul && set PYEXE=py
if not defined PYEXE where python >nul 2>nul && set PYEXE=python
if not defined PYEXE if exist "%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" set PYEXE="%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not defined PYEXE (
  echo Python was not found. Install it from python.org, tick "Add python.exe to PATH", then double-click this again.
  pause
  exit /b 1
)
%PYEXE% -m pip install --quiet pandas numpy
%PYEXE% -m lab.cryptobot
echo.
echo The bot stopped. See the messages above.
pause
