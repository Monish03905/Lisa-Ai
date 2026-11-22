@echo off
title Lisa — Register at Windows login
cd /d "%~dp0"

set TASK=Lisa Voice Assistant
set RUNNER=%~dp0start-background.cmd

schtasks /Query /TN "%TASK%" >nul 2>&1
if not errorlevel 1 (
  echo Task already exists. Updating...
  schtasks /Delete /TN "%TASK%" /F
)

schtasks /Create /TN "%TASK%" /TR "\"%RUNNER%\"" /SC ONLOGON /RL LIMITED /F
if errorlevel 1 (
  echo Failed. Try running this window as Administrator once.
  pause
  exit /b 1
)

echo Lisa will start minimized after each sign-in.
echo To remove:  uninstall-startup.cmd
pause
