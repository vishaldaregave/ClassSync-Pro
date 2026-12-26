# Start Classroom Captions service. Run once before class, keep window open.
$root = Split-Path -Parent $PSScriptRoot
$py = 'C:\workspace\.venv-asr\Scripts\python.exe'

$crt = Join-Path $env:USERPROFILE '.office-addin-dev-certs\localhost.crt'
if (-not (Test-Path $crt)) {
  Write-Host 'HTTPS certificate not installed, please run install.ps1 first' -ForegroundColor Red
  Read-Host 'Press Enter to exit'
  exit 1
}

$host.UI.RawUI.WindowTitle = 'Classroom Captions Service'

# Read port from config.json (UTF-8 encoding specified)
$port = 5901
try {
  $cfg = Get-Content (Join-Path $root 'service\config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
  if ($cfg.server.port) { $port = $cfg.server.port }
} catch { }

# If port is already in use, check process owner
$busy = $null
try {
  $c = New-Object Net.Sockets.TcpClient
  $c.Connect('127.0.0.1', $port)
  $c.Close()
  $busy = $true
} catch { $busy = $false }

if ($busy) {
  $owner = $null
  $line = netstat -ano | Select-String ":$port\s.*LISTENING" | Select-Object -First 1
  if ($line) {
    $ownerPid = ($line -split '\s+')[-1]
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId=$ownerPid" -ErrorAction SilentlyContinue
  }
  if ($owner -and $owner.CommandLine -match 'server\.py') {
    Write-Host "Service is already running (PID $($owner.ProcessId)), opening console directly..." -ForegroundColor Yellow
    Start-Process "https://localhost:$port/panel.html"
    Write-Host "`n(To restart: terminate that process, or run: Get-Process python | Stop-Process -Force)"
    Read-Host 'Press Enter to close'
    exit 0
  }
  Write-Host "Port $port is in use by another program: $(if ($owner) { "$($owner.Name) (PID $($owner.ProcessId))" } else { 'Unknown process' })" -ForegroundColor Red
  Write-Host "Please close it or change server.port in service\config.json." -ForegroundColor Red
  Read-Host 'Press Enter to exit'
  exit 1
}

# Automatically open console page once TCP port listens
$null = Start-Job -ScriptBlock {
  param($p, $u)
  for ($i = 0; $i -lt 120; $i++) {
    try {
      $c = New-Object Net.Sockets.TcpClient
      $c.Connect('127.0.0.1', $p)
      $c.Close()
      break
    } catch { Start-Sleep -Milliseconds 250 }
  }
  Start-Process "$u/panel.html"
} -ArgumentList $port, "https://localhost:$port"

Write-Host 'Starting service... (first lecture startup loads recognition models, ~10-40s)' -ForegroundColor Cyan
Write-Host "Console will open automatically in browser: https://localhost:$port/panel.html" -ForegroundColor Cyan
& $py (Join-Path $root 'service\server.py')

Write-Host "`nService stopped." -ForegroundColor Yellow
Read-Host 'Press Enter to close'
