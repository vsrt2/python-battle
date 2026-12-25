@echo off
setlocal
cd /d "%~dp0"
title Kino-Crocodile
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    py -3 -m venv .venv
    if errorlevel 1 goto :python_error
)
echo Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :install_error
echo.
echo Starting Kino-Crocodile...
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto :run_error
pause
exit /b 0
:python_error
echo Python 3 or Python Launcher not found, or venv creation failed.
echo Install Python 3 with the Python Launcher and try again.
pause
exit /b 1
:install_error
echo Dependency installation failed. Check your internet connection.
pause
exit /b 1
:run_error
echo Server failed. Read the error above.
pause
exit /b 1
