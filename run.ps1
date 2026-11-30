# NeonClipping launcher (Windows). Starts Ollama (if installed), launches NeonClipping, and opens the browser.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$ollamaExe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
if (Test-Path $ollamaExe) {
    try {
        Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:11434/api/tags" -TimeoutSec 1 | Out-Null
    } catch {
        Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Hidden
    }
}

if (-not (Test-Path .venv/Scripts/python.exe)) {
    $py311 = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
    if (Test-Path $py311) {
        & $py311 -m venv .venv
    } else {
        python -m venv .venv
    }
    .venv/Scripts/python.exe -m pip install -r requirements.txt
}

if (-not $env:NEONCLIPPING_PORT) {
    $env:NEONCLIPPING_PORT = "8770"
}

try {
    Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$env:NEONCLIPPING_PORT/healthz" -TimeoutSec 2 | Out-Null
    Start-Process "http://127.0.0.1:$env:NEONCLIPPING_PORT"
    exit 0
} catch {}

Start-Process powershell -WindowStyle Hidden -ArgumentList "-NoProfile", "-Command", "for(`$i=0;`$i -lt 60;`$i++){try{Invoke-WebRequest -UseBasicParsing http://127.0.0.1:$env:NEONCLIPPING_PORT/healthz -TimeoutSec 2 | Out-Null; Start-Process http://127.0.0.1:$env:NEONCLIPPING_PORT; break}catch{Start-Sleep 1}}"
.venv/Scripts/python.exe app.py
