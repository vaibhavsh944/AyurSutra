@echo off
title AyurSutra - Panchakarma Hospital Management Platform
color 0A
cls
set "PATH=%USERPROFILE%\.local\bin;C:\Program Files\Docker\Docker\resources\bin;%PATH%"
cd /d "%~dp0"

echo =====================================================================
echo               AYURSUTRA CLINICAL MANAGEMENT SYSTEM
echo =====================================================================
echo.

:: 1. If frontend and patient app are already running, open browsers directly!
powershell -Command "try { $r1 = Invoke-WebRequest -Uri 'http://127.0.0.1:5179' -UseBasicParsing -TimeoutSec 2; $r2 = Invoke-WebRequest -Uri 'http://127.0.0.1:5180' -UseBasicParsing -TimeoutSec 2; exit 0 } catch { exit 1 }" >nul 2>&1
if %errorlevel% equ 0 (
    echo [STATUS] AyurSutra services are already online and ready!
    echo Opening Staff UI at http://localhost:5179 and Patient Dashboard at http://localhost:5180 ...
    start "" http://localhost:5179
    start "" http://localhost:5180
    ping 127.0.0.1 -n 2 >nul
    exit /b 0
)

echo [1/3] Checking Docker daemon status...
docker info >nul 2>&1
if %errorlevel% neq 0 (
    color 0C
    echo [ERROR] Docker is not running or not responsive!
    echo Please ensure Docker Desktop / WSL is started and run this launcher again.
    echo.
    pause
    exit /b 1
)

echo [2/3] Starting AyurSutra containers (Database, Backend, AI, Frontend, Patient App)...
docker compose up -d

echo [3/3] Waiting for AyurSutra Web & From-Scratch AI Services to be ready...
:WAIT_LOOP
ping 127.0.0.1 -n 2 >nul
powershell -Command "try { $r0 = Invoke-WebRequest -Uri 'http://127.0.0.1:8100/health' -UseBasicParsing -TimeoutSec 2; $r1 = Invoke-WebRequest -Uri 'http://127.0.0.1:4100/health' -UseBasicParsing -TimeoutSec 2; $r2 = Invoke-WebRequest -Uri 'http://127.0.0.1:5179' -UseBasicParsing -TimeoutSec 2; $r3 = Invoke-WebRequest -Uri 'http://127.0.0.1:5180' -UseBasicParsing -TimeoutSec 2; exit 0 } catch { exit 1 }" >nul 2>&1
if %errorlevel% neq 0 (
    echo       Services are starting up... please wait...
    goto WAIT_LOOP
)

echo.
echo =====================================================================
echo  [SUCCESS] AyurSutra is READY!
echo  Staff UI:          http://localhost:5179
echo  Patient Dashboard: http://localhost:5180
echo  Launching default web browser now...
echo =====================================================================
start "" http://localhost:5179
start "" http://localhost:5180
echo.
echo You can keep this window open or close it at any time.
echo To stop the application later, run: docker compose stop
echo.
ping 127.0.0.1 -n 3 >nul
