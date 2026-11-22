@echo off
title Lisa — Listening for "Hey Lisa"
cd /d "%~dp0"

set PYTHONPATH=%CD%

echo ==========================================
echo              Starting Lisa
echo ==========================================
echo.

REM Check .env
if not exist ".env" (
    echo ERROR: Missing .env
    echo Please run install.cmd first.
    echo.
    pause
    exit /b 1
)

REM Check virtual environment
if not exist ".venv-runtime\Scripts\python.exe" (
    echo ERROR: Lisa virtual environment not found.
    echo.
    echo Please run install.cmd first.
    pause
    exit /b 1
)

REM Use Lisa's dedicated Python 3.11 environment
set "PYTHON=%~dp0.venv-runtime\Scripts\python.exe"

echo Python:
"%PYTHON%" --version

echo.
echo Environment:
echo %~dp0.venv-runtime

echo.
echo ------------------------------------------
echo Lisa is starting...
echo Say "Hey Lisa" followed by your command.
echo ------------------------------------------
echo.

if not exist "%LOCALAPPDATA%\Lisa\voiceprint.npz" (
    echo Voice commands stay locked until you enroll once with enroll-voice.cmd.
    echo Ctrl+Shift+Space dictation and the typed window work without enrollment.
)

"%PYTHON%" run.py

if errorlevel 1 (
    echo.
    echo ==========================================
    echo Lisa stopped because an error occurred.
    echo ==========================================
    echo.
    pause
)
