@echo off
schtasks /Delete /TN "Lisa Voice Assistant" /F 2>nul
echo Startup task removed ^(if it existed^).
pause
