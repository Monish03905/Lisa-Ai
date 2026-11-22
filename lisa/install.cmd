@echo off
title Lisa — Install
cd /d "%~dp0"

echo ==========================================
echo        Lisa AI Assistant Installer
echo ==========================================
echo.

REM ------------------------------------------
REM Check for Python 3.11
REM ------------------------------------------
set "BASEPY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not exist "%BASEPY%" (
    where py >nul 2>&1
    if errorlevel 1 (
        echo ERROR: Install Python 3.11 from python.org, then run this again.
        pause
        exit /b 1
    )
    set "BASEPY=py -3.11"
)

echo Python 3.11 found.
echo.

REM ------------------------------------------
REM Create virtual environment if missing
REM ------------------------------------------
if not exist ".venv-runtime\Scripts\python.exe" (
    echo Creating Lisa virtual environment...
    %BASEPY% -m venv .venv-runtime

    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )

    echo Virtual environment created.
) else (
    echo Existing Lisa virtual environment found.
)

echo.

REM ------------------------------------------
REM Always use .venv Python
REM ------------------------------------------
set "PYTHON=%~dp0.venv-runtime\Scripts\python.exe"
set "PIP=%~dp0.venv-runtime\Scripts\pip.exe"

echo Using:
echo %PYTHON%
echo.

REM ------------------------------------------
REM Verify Python version
REM ------------------------------------------
"%PYTHON%" --version

echo.

REM ------------------------------------------
REM Upgrade pip
REM ------------------------------------------
echo Upgrading pip...
"%PYTHON%" -m pip install --upgrade pip

if errorlevel 1 (
    echo ERROR: Failed to upgrade pip.
    pause
    exit /b 1
)

echo.

REM ------------------------------------------
REM Install Lisa dependencies
REM ------------------------------------------
echo Installing Lisa dependencies...
echo This may take several minutes.
echo.

"%PYTHON%" -m pip install -r requirements.txt

if errorlevel 1 (
    echo.
    echo ==========================================
    echo ERROR: Dependency installation failed.
    echo ==========================================
    pause
    exit /b 1
)

echo.

REM ------------------------------------------
REM Verify PyAudio
REM ------------------------------------------
echo Checking PyAudio...

"%PYTHON%" -c "import pyaudio; print('PyAudio OK')"

if errorlevel 1 (
    echo ERROR: PyAudio is not working.
    pause
    exit /b 1
)

REM ------------------------------------------
REM Verify SpeechRecognition
REM ------------------------------------------
echo Checking SpeechRecognition...

"%PYTHON%" -c "import speech_recognition as sr; print('SpeechRecognition OK')"

if errorlevel 1 (
    echo ERROR: SpeechRecognition is not working.
    pause
    exit /b 1
)

echo.

REM ------------------------------------------
REM Create .env
REM ------------------------------------------
if not exist ".env" (
    copy /Y ".env.example" ".env" >nul
    echo Created .env
)

REM ------------------------------------------
REM Create contacts.json
REM ------------------------------------------
if not exist "contacts.json" (
    copy /Y "contacts.example.json" "contacts.json" >nul
    echo Created contacts.json
)

REM Create an easy-access desktop shortcut to the native Lisa app.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Lisa.lnk'); $s.TargetPath='%~dp0.venv-runtime\Scripts\pythonw.exe'; $s.Arguments=[char]34 + '%~dp0run.py' + [char]34; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%SystemRoot%\System32\SHELL32.dll,22'; $s.Save()" >nul 2>&1

echo.
echo ==========================================
echo       Lisa installation completed!
echo ==========================================
echo.
echo Python:
echo   3.11
echo.
echo Environment:
echo   .venv-runtime
echo.
echo PyAudio:
echo   Working
echo.
echo SpeechRecognition:
echo   Working
echo.
echo Next steps:
echo   1. Edit .env
echo   2. Add your API key if required
echo   3. Run enroll-voice.cmd once to enroll your voice locally
echo   4. Run start.cmd
echo.
pause
