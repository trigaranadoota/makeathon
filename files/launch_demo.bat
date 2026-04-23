@echo off
title VisionQC Demo Launcher
color 0A

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║   VisionQC — Industrial Defect Detection  ║
echo  ║           DEMO LAUNCHER v1.1              ║
echo  ╚══════════════════════════════════════════╝
echo.

:: ── Cleanup old sessions ──
echo [1/5] Cleaning up old sessions...
taskkill /F /IM python.exe /T >nul 2>&1
timeout /t 1 /nobreak >nul
echo       Done.
echo.

:: ── Check Python 3.10 ──
echo [2/5] Checking environment...
py -3.10 --version >nul 2>&1
if %errorlevel% neq 0 (
  echo [ERROR] Python 3.10 not found.
  pause
  exit /b 1
)

:: ── Install dependencies ──
echo [3/5] Syncing dependencies...
py -3.10 -m pip install -q -r backend/requirements.txt
echo       Done.
echo.

:: ── Launch FastAPI Backend ──
echo [4/5] Starting Neural Core Backend (Port 8000)...
:: Note: This also starts the 3D Simulation window
start "VisionQC - Backend API" cmd /k "cd backend && py -3.10 -m uvicorn main:app --host 0.0.0.0 --port 8000"
timeout /t 8 /nobreak >nul

:: ── Serve Frontend ──
echo [5/5] Serving Dashboard on http://localhost:3000 ...
start "VisionQC - Frontend" cmd /k "cd frontend && py -3.10 -m http.server 3000"
timeout /t 2 /nobreak >nul

:: ── Open browser ──
start "" "http://localhost:3000/index.html"

echo.
echo  ╔══════════════════════════════════════════╗
echo  ║             DEMO IS RUNNING!              ║
echo  ║                                           ║
echo  ║  Browser:  http://localhost:3000          ║
echo  ║  API Docs:  http://localhost:8000/docs    ║
echo  ╚══════════════════════════════════════════╝
echo.
echo  SIMULATION: Ready in separate 3D window.
echo  DETECTION:  Wait for browser, then click START.
echo.
echo  Press any key to close this launcher (demo keeps running)
pause >nul
