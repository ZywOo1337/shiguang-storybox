$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12+ is required.' }
}
& '.venv/Scripts/python.exe' -c "import fastapi, uvicorn, reportlab, PIL, imageio_ffmpeg"
if ($LASTEXITCODE -ne 0) {
    & '.venv/Scripts/python.exe' -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}
$env:PYTHONPATH = Join-Path $PSScriptRoot 'src'
& '.venv/Scripts/python.exe' -m xingya.bootstrap
if ($LASTEXITCODE -ne 0) { throw 'Sample library initialization failed.' }
Write-Host 'Shiguang Storybox: http://127.0.0.1:8765'
& '.venv/Scripts/python.exe' -m uvicorn xingya.app:app --app-dir src --host 127.0.0.1 --port 8765
