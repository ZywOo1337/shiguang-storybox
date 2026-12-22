$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
Add-Type -AssemblyName System.Speech
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
$speech.SelectVoice('Microsoft Huihui Desktop')
$speech.Rate = -1
$sampleRows = Get-Content -LiteralPath 'tmp/narration.json' -Encoding UTF8 -Raw | ConvertFrom-Json
New-Item -ItemType Directory -Force 'web/assets/audio' | Out-Null
foreach ($row in $sampleRows) {
    $wavePath = Join-Path $projectRoot ('tmp/' + $row.slug + '-' + $row.page_id + '.wav')
    $speech.SetOutputToWaveFile($wavePath)
    $speech.Speak($row.title + [char]0x3002 + $row.text)
    $speech.SetOutputToNull()
}
$speech.Dispose()
Write-Output 'Local Chinese sample narration WAV files generated.'
