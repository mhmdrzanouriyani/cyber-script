@echo off
REM MOHIX NET SCANNER - Part 01
REM Usage:  run_part01.bat           -> real scan of your own network (asks for Admin)
REM         run_part01.bat --demo    -> fake devices, for recording
REM Run install.bat once first.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [!] Not installed yet. Running install.bat first...
    call "%~dp0install.bat"
    if not exist ".venv\Scripts\python.exe" exit /b 1
)
set "PY=%~dp0.venv\Scripts\python.exe"

REM Real scans need Administrator rights (UAC prompt); demo does not.
net session >nul 2>&1
if errorlevel 1 (
    if /I not "%~1"=="--demo" (
        echo Requesting Administrator rights...
        if "%~1"=="" (
            powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
        ) else (
            powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%*' -Verb RunAs"
        )
        exit /b
    )
)

REM Prefer Windows Terminal (cmd.exe draws the UI badly).
where wt >nul 2>&1
if not errorlevel 1 (
    wt -d "%~dp0part01_wifi_scanner" cmd /k ""%PY%" main.py %*"
) else (
    cd /d "%~dp0part01_wifi_scanner"
    "%PY%" main.py %*
    pause
)
