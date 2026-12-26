Write-Host "Starting ClassSync Services..." -ForegroundColor Cyan

Write-Host "[1/3] Starting Backend Live Caption Service (Port 5901)..." -ForegroundColor Yellow
Start-Process cmd -ArgumentList '/k', 'python -u -m backend.service.server --port 5901'

Write-Host "[2/3] Starting Desktop Web App (Port 3000)..." -ForegroundColor Yellow
Start-Process cmd -ArgumentList '/k', 'cd frontend && npm run dev'

Write-Host "[3/3] Starting Companion Mobile App (Port 3001)..." -ForegroundColor Yellow
Start-Process cmd -ArgumentList '/k', 'cd mobile && npm run dev -- --port 3001'

Write-Host "`nAll services launched in dedicated terminal windows!" -ForegroundColor Green
Write-Host "Desktop Web App: http://localhost:3000/" -ForegroundColor White
Write-Host "Mobile App:      http://localhost:3001/" -ForegroundColor White
Write-Host "Backend Health:  https://localhost:5901/health" -ForegroundColor White
Write-Host "`nDefault Demo Credentials:" -ForegroundColor Cyan
Write-Host "Email:    demo_prof@iitb.ac.in" -ForegroundColor White
Write-Host "Password: DemoIndia2026!" -ForegroundColor White
