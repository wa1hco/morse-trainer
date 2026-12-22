@echo off
REM SPDX-License-Identifier: GPL-3.0-or-later
REM Double-click this on Windows to open Morse Trainer from this folder.
setlocal EnableExtensions
cd /d "%~dp0\.."
set "ROOT=%CD%"
set "VENV_PY=%ROOT%\.venv\Scripts\python.exe"
set "STAMP=%ROOT%\.venv\.morse-trainer-stamp"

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

if not exist "%VENV_PY%" (
  %BASE% -m venv "%ROOT%\.venv"
  if errorlevel 1 (
    mshta "javascript:alert('Morse Trainer could not prepare its own folder. Install Python from python.org, including Add Python to PATH, then double-click this file again.');close()"
    exit /b 1
  )
)

set "VERSION="
for /f "usebackq tokens=2 delims==" %%A in (`findstr /b /c:"__version__" "%ROOT%\morse_trainer\__init__.py"`) do set "VERSION=%%A"
set "VERSION=%VERSION: =%"
set "VERSION=%VERSION:"=%"

set "NEED_SETUP=1"
if exist "%STAMP%" if defined VERSION (
  set "STAMPED="
  set /p STAMPED=<"%STAMP%"
  if /i "%STAMPED%"=="%VERSION%" (
    "%VENV_PY%" -c "import PySide6, numpy, sounddevice" >nul 2>&1
    if not errorlevel 1 set "NEED_SETUP=0"
  )
)

if "%NEED_SETUP%"=="1" (
  "%VENV_PY%" -m pip install -e "%ROOT%"
  if errorlevel 1 (
    mshta "javascript:alert('Setup could not finish. Check that this computer is online, then double-click this file again.');close()"
    exit /b 1
  )
  if defined VERSION >"%STAMP%" echo %VERSION%
)

if exist "%ROOT%\.venv\Scripts\pythonw.exe" (
  start "" "%ROOT%\.venv\Scripts\pythonw.exe" -m morse_trainer
) else (
  start "" "%VENV_PY%" -m morse_trainer
)
