@echo off
REM SPDX-License-Identifier: GPL-3.0-or-later
REM Double-click this on Windows to open Morse Trainer.
setlocal
cd /d "%~dp0\.."
set "ROOT=%CD%"

where python >nul 2>&1
if errorlevel 1 (
  where py >nul 2>&1
  if errorlevel 1 (
    mshta "javascript:alert('Python 3 was not found. Install Python from python.org and tick the box that adds Python to PATH. Then double-click this file again.');close()"
    exit /b 1
  )
  set "BASE=py -3"
) else (
  set "BASE=python"
)

if not exist "%ROOT%\.venv\Scripts\python.exe" (
  %BASE% -m venv "%ROOT%\.venv"
  if errorlevel 1 (
    mshta "javascript:alert('Morse Trainer could not prepare its own folder. Install Python from python.org, including Add Python to PATH, then double-click this file again.');close()"
    exit /b 1
  )
)

"%ROOT%\.venv\Scripts\python.exe" -m pip install -e "%ROOT%"
if errorlevel 1 (
  mshta "javascript:alert('Setup could not finish. Check that this computer is online, then double-click this file again.');close()"
  exit /b 1
)

if exist "%ROOT%\.venv\Scripts\pythonw.exe" (
  start "" "%ROOT%\.venv\Scripts\pythonw.exe" -m morse_trainer
) else (
  start "" "%ROOT%\.venv\Scripts\python.exe" -m morse_trainer
)
