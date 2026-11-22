@echo off
cd /d "%~dp0"
set PYTHONPATH=%CD%
"%~dp0.venv-runtime\Scripts\pythonw.exe" "%~dp0run.py" --minimized
