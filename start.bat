@echo off
echo Starting ClassSync Services...

echo [1/3] Starting Backend Live Caption Service (Port 5901)...
start "ClassSync Backend (Port 5901)" cmd /k "python -u -m backend.service.server --port 5901"

echo [2/3] Starting Desktop Web App (Port 3000)...
start "ClassSync Desktop Web App (Port 3000)" cmd /k "cd frontend && npm run dev"

echo [3/3] Starting Companion Mobile App (Port 3001)...
start "ClassSync Mobile App (Port 3001)" cmd /k "cd mobile && npm run dev -- --port 3001"

echo.
echo ==========================================================
echo All services launched in dedicated terminal windows!
echo - Desktop Web App: http://localhost:3000/
echo - Mobile App:      http://localhost:3001/
echo - Backend Health:  https://localhost:5901/health
echo.
echo Default Demo Credentials:
echo - Email:    demo_prof@iitb.ac.in
echo - Password: DemoIndia2026!
echo ==========================================================
