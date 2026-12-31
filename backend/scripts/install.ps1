# Classroom Live Captions — One-time installation script
# Usage: Run in PowerShell: .\install.ps1
# A Windows certificate trust dialog will prompt to install localhost HTTPS dev certificate; click Yes.

$ErrorActionPreference = 'Stop'
$root   = Split-Path -Parent $PSScriptRoot
$py     = 'C:\workspace\.venv-asr\Scripts\python.exe'
$addin  = Join-Path $root 'addin'
$manifest = Join-Path $addin 'manifest.xml'

function Step($n, $t) { Write-Host "`n[$n] $t" -ForegroundColor Cyan }

Write-Host "Classroom Captions · Installation" -ForegroundColor White

# ---------------------------------------------------------------- 1
Step 1 'Check Python environment'
if (-not (Test-Path $py)) { throw "Python executable not found: $py" }
& $py -c "import faster_whisper, onnxruntime, soundfile, scipy, numpy; print('  Core dependencies OK')"

Step 2 'Install audio capture & service dependencies'
& $py -m pip install --quiet --disable-pip-version-check sounddevice soundcard aiohttp python-dotenv pillow comtypes sherpa-onnx
if ($LASTEXITCODE -ne 0) { throw 'pip installation failed' }
Write-Host '  sounddevice / soundcard / aiohttp / pillow / comtypes / sherpa-onnx OK'
Write-Host '  (FunASR backend optional: pip install funasr)' -ForegroundColor DarkGray

# ---------------------------------------------------------------- 3
Step 3 'Check voiceprint speaker model'
$spk = Join-Path $root 'service\models\3dspeaker_speech_eres2netv2_sv_zh-cn_16k-common.onnx'
if (Test-Path $spk) {
  Write-Host ("  eres2netv2 voiceprint model exists ({0:N0} MB)" -f ((Get-Item $spk).Length/1MB))
} else {
  Write-Host '  Downloading ERes2NetV2 voiceprint model (68MB)...'
  $u = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_eres2netv2_sv_zh-cn_16k-common.onnx'
  New-Item -ItemType Directory -Force -Path (Split-Path $spk) | Out-Null
  $ProgressPreference = 'SilentlyContinue'
  Invoke-WebRequest -Uri $u -OutFile $spk -UseBasicParsing
  Write-Host '  Download complete'
}

# ---------------------------------------------------------------- 3b
Step 4 'Check speech recognition models'
$models = @(
  @{ dir = 'sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17'; mb = 1123
     url = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17.tar.bz2'
     why = 'SenseVoice — Default recognition backend' },
  @{ dir = 'sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20'; mb = 531
     url = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20.tar.bz2'
     why = 'Streaming zipformer — Real-time streaming recognition' },
  @{ dir = 'sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12'; mb = 285
     url = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/punctuation-models/sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12.tar.bz2'
     why = 'Punctuation model — Post-processing punctuation for streaming' }
)
$mdir = Join-Path $root 'service\models'
New-Item -ItemType Directory -Force -Path $mdir | Out-Null
foreach ($m in $models) {
  $target = Join-Path $mdir $m.dir
  if (Test-Path $target) { Write-Host "  Found $($m.why)"; continue }
  Write-Host "  Downloading $($m.why) (~$($m.mb) MB)..."
  $tmp = Join-Path $mdir 'dl.tar.bz2'
  $ProgressPreference = 'SilentlyContinue'
  Invoke-WebRequest -Uri $m.url -OutFile $tmp -UseBasicParsing
  Push-Location $mdir; tar -xjf 'dl.tar.bz2'; Pop-Location
  Remove-Item $tmp -Force
  if (-not (Test-Path $target)) { throw "Failed to unpack $target" }
  Write-Host '    OK'
}

# ---------------------------------------------------------------- 4
Step 5 'Generate icons'
& $py (Join-Path $root 'service\gen_icons.py') | Out-Null
Write-Host '  Icons OK'

# ---------------------------------------------------------------- 5
Step 6 'Install local HTTPS dev certificate'
$certDir = Join-Path $env:USERPROFILE '.office-addin-dev-certs'
$crt = Join-Path $certDir 'localhost.crt'
if (Test-Path $crt) {
  Write-Host '  Certificate exists, skipping'
} else {
  Write-Host '  A certificate trust prompt will appear, please click Yes' -ForegroundColor Yellow
  npx --yes office-addin-dev-certs install
  if (-not (Test-Path $crt)) { throw 'Certificate generation failed. Verify Node.js is installed.' }
  Write-Host '  Certificate OK'
}

# ---------------------------------------------------------------- 6
Step 7 'Validate manifest'
$v = npx --yes office-addin-manifest validate $manifest 2>&1 | Out-String
if ($v -notmatch 'The manifest is valid') {
  Write-Host $v
  throw 'Manifest validation failed. Check errors above.'
}
Write-Host '  Manifest valid'

# ---------------------------------------------------------------- 7
Step 8 'Register add-in with Word'
$key = 'HKCU:\Software\Microsoft\Office\16.0\WEF\Developer'
if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
New-ItemProperty -Path $key -Name $manifest -Value $manifest -PropertyType String -Force | Out-Null
Write-Host "  Registered: $manifest"

# ---------------------------------------------------------------- 8
Step 9 'Check available audio sources'
& $py -c @"
import sys; sys.path.insert(0, r'$root\service')
import audio
for d in audio.list_devices():
    tag = 'Microphone' if d['kind']=='mic' else 'System Audio'
    star = ' <- Default' if d['default'] else ''
    print(f\"  [{d['id']:>5}] {tag}  {d['name'][:42]}{star}\")
"@

# ---------------------------------------------------------------- 10
Step 10 'Create desktop shortcut'
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Classroom Captions.lnk'
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = 'powershell.exe'
$sc.Arguments = "-ExecutionPolicy Bypass -File `"`$(Join-Path $PSScriptRoot 'start.ps1')`""
$sc.WorkingDirectory = $root
$sc.IconLocation = 'shell32.dll,138'
$sc.Description = 'Start Classroom Captions service and open console'
$sc.Save()
Write-Host "  Desktop shortcut created: Classroom Captions"

Write-Host "`nInstallation complete." -ForegroundColor Green
Write-Host @"

Next steps:
  1. Double click the "Classroom Captions" shortcut on your Desktop (keep window open)
  2. Open Microsoft Word to your notes document
  3. In console, select course and mic, then click "Start Listening"
"@
