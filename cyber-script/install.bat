@echo off
REM ==========================================================
REM  MohixCode Cyber Series - one-click installer (Windows)
REM  1) checks Python 3.9+   (offers to install it with winget)
REM  2) creates a private virtual environment in .venv
REM  3) installs textual, rich, scapy into it
REM  4) checks Npcap         (needed by scapy to send packets)
REM  5) checks Windows Terminal (optional, for the best look)
REM ==========================================================
setlocal
cd /d "%~dp0"
title MohixCode Cyber Series - Installer
echo.
echo   __  __  ___  _  _ _____  __
echo  ^|  \/  ^|/ _ \^| ^|^| ^|_ _\ \/ /    CYBER SERIES INSTALLER
echo  ^| ^|\/^| ^| (_) ^| __ ^|^| ^| ^>  ^<     youtube.com/@mohixcodee
echo  ^|_^|  ^|_^|\___/^|_^|^|_^|___/_/\_\
echo.

REM ---------- 1) Python ----------
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if not defined PY (
    python -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    echo [!] Python 3.9 or newer was not found.
    where winget >nul 2>&1
    if errorlevel 1 (
        echo     Install it from https://www.python.org/downloads/
        echo     IMPORTANT: tick "Add python.exe to PATH" during setup.
        start "" https://www.python.org/downloads/
        goto :fail
    )
    choice /C YN /M "    Install Python 3.12 now with winget"
    if errorlevel 2 goto :fail
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    echo.
    echo [i] Python installed. CLOSE this window and run install.bat again
    echo     so Windows picks up the new PATH.
    goto :end
)
for /f "delims=" %%v in ('%PY% -c "import sys; print(sys.version.split()[0])"') do set "PYVER=%%v"
echo [OK] Python %PYVER% found

REM ---------- 2) Virtual environment ----------
if not exist ".venv\Scripts\python.exe" (
    echo [..] Creating virtual environment in .venv
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [!] Could not create the virtual environment.
        goto :fail
    )
)
echo [OK] Virtual environment ready (.venv)

REM ---------- 3) Packages ----------
echo [..] Installing packages (textual, rich, scapy)...
".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet --disable-pip-version-check
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
    echo [!] Package install failed. Check your internet connection and try again.
    goto :fail
)
".venv\Scripts\python.exe" -c "import textual, rich, scapy" >nul 2>&1
if errorlevel 1 (
    echo [!] Packages installed but cannot be imported.
    goto :fail
)
echo [OK] Packages installed

REM ---------- 4) Npcap ----------
sc query npcap >nul 2>&1
if errorlevel 1 (
    echo.
    echo [!] Npcap is NOT installed. Real network scans need it; --demo mode works without it.
    echo     In the Npcap installer, TICK: "Install Npcap in WinPcap API-compatible Mode"
    choice /C YN /M "    Open the Npcap download page now"
    if not errorlevel 2 start "" https://npcap.com/#download
) else (
    echo [OK] Npcap found
)

REM ---------- 5) Windows Terminal (optional) ----------
where wt >nul 2>&1
if errorlevel 1 (
    echo.
    echo [i] Windows Terminal not found. The UI looks much better in it.
    where winget >nul 2>&1
    if not errorlevel 1 (
        choice /C YN /M "    Install Windows Terminal with winget"
        if not errorlevel 2 winget install -e --id Microsoft.WindowsTerminal --accept-package-agreements --accept-source-agreements
    )
) else (
    echo [OK] Windows Terminal found
)

echo.
echo ==========================================================
echo  DONE!  Run a part with:
echo     run_part01.bat --demo     (safe demo, no admin needed)
echo     run_part01.bat            (real scan of YOUR network)
echo  Only scan networks you own or have permission to test.
echo ==========================================================
goto :end

:fail
echo.
echo Installation did not finish. Fix the problem above and run install.bat again.

:end
echo.
pause
endlocal
