param([switch]$SkipOllama, [string]$OllamaModel = 'qwen2.5:3b')

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
function Assert-Exit($Action) {
    if ($LASTEXITCODE -ne 0) { throw "$Action failed (exit $LASTEXITCODE)." }
}

Push-Location $Root
try {
    if (!(Test-Path $Python)) {
        if ([IO.DriveInfo]::new([IO.Path]::GetPathRoot($Root)).AvailableFreeSpace -lt 2GB) {
            throw 'Allow at least 2 GB for the Python environment.'
        }
        py -3.11 -m venv .venv
        Assert-Exit 'Creating the Python 3.11 environment'
    }
    & $Python -m pip install --no-cache-dir -r backend/requirements-local.txt
    Assert-Exit 'Installing local Python dependencies'
    & $Python -m pip check
    Assert-Exit 'Checking Python dependency compatibility'
    & $Python backend/scripts/provision_local_ai.py
    Assert-Exit 'Provisioning local model assets'
    if (!$SkipOllama) {
        $LocalOllama = 'http://127.0.0.1:11434'
        try { $InstalledModels = (Invoke-RestMethod "$LocalOllama/api/tags" -TimeoutSec 5).models.name }
        catch { throw 'Start Ollama on 127.0.0.1:11434 before setup, or use -SkipOllama.' }
        if ($OllamaModel -notin $InstalledModels) {
            $Body = @{model = $OllamaModel; stream = $false} | ConvertTo-Json -Compress
            $Result = Invoke-RestMethod "$LocalOllama/api/pull" -Method Post -ContentType 'application/json' -Body $Body -TimeoutSec 3600
            if ($Result.status -ne 'success') { throw "Ollama did not install $OllamaModel." }
        }
    }
    $ArgsLocal = @('backend/scripts/preflight.py', '--ollama-model', $OllamaModel)
    if ($SkipOllama) { $ArgsLocal += '--skip-ollama' }
    & $Python @ArgsLocal
    Assert-Exit 'Local AI preflight'
} finally {
    Pop-Location
}
