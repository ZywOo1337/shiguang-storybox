$ErrorActionPreference = 'Stop'
$payload = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Speech
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice = $speech.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'zh-CN' } | Select-Object -First 1
    if ($null -eq $voice) { throw 'No local Chinese speech voice available.' }
    $speech.SelectVoice($voice.VoiceInfo.Name)
    $speech.Rate = -1
    $speech.SetOutputToWaveFile($payload.output)
    $speech.Speak($payload.text)
} finally {
    $speech.Dispose()
}
