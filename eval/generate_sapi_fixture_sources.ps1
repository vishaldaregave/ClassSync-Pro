param(
    [Parameter(Mandatory = $true)]
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    16000,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono
)

$fixtures = @(
    @{
        Name = 'technical-lecture'
        Voice = 'Microsoft David Desktop'
        Text = 'Today we will compare the cache hit ratio, page faults, and resident set size.'
    },
    @{
        Name = 'speaker-a'
        Voice = 'Microsoft David Desktop'
        Text = 'The cache stores recently used data in a fast memory.'
    },
    @{
        Name = 'speaker-b'
        Voice = 'Microsoft Zira Desktop'
        Text = 'The page table maps each virtual address to a physical frame.'
    }
)

foreach ($fixture in $fixtures) {
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    try {
        $available = $synth.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }
        if ($available -notcontains $fixture.Voice) {
            throw "Required local SAPI voice is not installed: $($fixture.Voice)"
        }
        $synth.SelectVoice($fixture.Voice)
        $synth.SetOutputToWaveFile((Join-Path $OutputDirectory "$($fixture.Name).wav"), $format)
        $synth.Speak($fixture.Text)
        $synth.SetOutputToNull()
        Set-Content -LiteralPath (Join-Path $OutputDirectory "$($fixture.Name).txt") `
            -Value $fixture.Text -Encoding UTF8 -NoNewline
    }
    finally {
        $synth.Dispose()
    }
}
