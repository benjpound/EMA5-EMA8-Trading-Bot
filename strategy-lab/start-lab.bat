@echo off
rem Double-click this file to start Strategy Lab. It opens the Strategy City in your browser and keeps researching.
rem Data: --source etf (real ETF prices 2000-yesterday, downloads once, no keys), --source history (1999-2018 indexes)
rem or --source alpaca (live paper, needs keys). Each source keeps its own state file.
cd /d "%~dp0"
title Strategy Lab (close this window to stop)
set PYEXE=
where py >nul 2>nul && set PYEXE=py
if not defined PYEXE where python >nul 2>nul && set PYEXE=python
if not defined PYEXE if exist "%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe" set PYEXE="%LOCALAPPDATA%\Python\pythoncore-3.15-64\python.exe"
if not defined PYEXE (
  echo Python was not found. Install it from python.org, tick "Add python.exe to PATH", then double-click this again.
  pause
  exit /b 1
)
%PYEXE% -m pip install --quiet arch
set SIGNED=
:start
%PYEXE% -m lab.run --source etf --state state\etf_state.json --claude-cli --forever --dashboard
if not "%ERRORLEVEL%"=="3" goto stopped
if defined SIGNED goto stopped
rem 3 means Claude Code needs signing in: do it now, then start the lab again
echo.
%PYEXE% -m lab.login
if errorlevel 1 goto stopped
set SIGNED=1
echo.
echo Starting the lab again...
goto start
:stopped
echo.
echo The lab stopped. See the messages above.
pause
