@echo off
title Lisa - Local Voice Enrollment
cd /d "%~dp0"
set "PYTHON=%~dp0.venv-runtime\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo Lisa is not installed yet. Run install.cmd first.
  pause
  exit /b 1
)
echo Speak the four displayed phrases in a quiet room.
echo Close the Lisa window first if it is running, so the microphone is free.
echo Lisa stores an embedding on this Windows account; raw samples are not saved.
"%PYTHON%" run.py --enroll-voice
if errorlevel 1 pause
pause
