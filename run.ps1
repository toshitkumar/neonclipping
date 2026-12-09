# NeonClipping zero-setup launcher (Windows). Auto-installs Python/FFmpeg/.venv if missing, then starts NeonClipping.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
Set-Location $PSScriptRoot

function Find-RealPython {
    $cands = @()
    foreach ($n in @('python', 'python3')) {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c -and $c.Source -notmatch 'WindowsApps') { $cands += $c.Source }
    }
    $cands += @(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object FullName)
    $cands += @(Get-ChildItem "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object FullName)
    foreach ($p in $cands) {
        try {
            $v = & $p -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and [version]$v -ge [version]'3.10' -and [version]$v -lt [version]'3.14') { return $p }
        } catch {}
    }
    return $null
}

$ollamaExe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
if (Test-Path $ollamaExe) {
    try {
        Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:11434/api/tags" -TimeoutSec 1 | Out-Null
    } catch {
        Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Hidden
    }
}

$ownFf = Join-Path $PSScriptRoot 'ffmpeg\bin'
if (Test-Path (Join-Path $ownFf 'ffmpeg.exe')) {
    $env:PATH = "$ownFf;$env:PATH"
} elseif (-not ((Get-Command ffmpeg -ErrorAction SilentlyContinue) -and (Get-Command ffprobe -ErrorAction SilentlyContinue))) {
    Write-Host "  FFmpeg nahi mila — portable FFmpeg download ho raha hai (one-time)..." -ForegroundColor Cyan
    $zip = Join-Path $env:TEMP 'ffmpeg-essentials.zip'
    $tmp = Join-Path $env:TEMP 'ffmpeg-unpack'
    Invoke-WebRequest -UseBasicParsing -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile $zip
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    $root = Get-ChildItem $tmp -Directory | Select-Object -First 1
    New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'ffmpeg') | Out-Null
    Copy-Item (Join-Path $root.FullName 'bin') (Join-Path $PSScriptRoot 'ffmpeg') -Recurse -Force
    Remove-Item $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
    $env:PATH = "$ownFf;$env:PATH"
}

$venvPy = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    $py = Find-RealPython
    if (-not $py) {
        Write-Host "  Python 3.12 nahi mila — auto-install ho raha hai (one-time)..." -ForegroundColor Cyan
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            try {
                & winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Null
                $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
                $py = Find-RealPython
            } catch {}
        }
        if (-not $py) {
            $installer = Join-Path $env:TEMP 'python-3.12-installer.exe'
            Invoke-WebRequest -UseBasicParsing -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile $installer
            Start-Process -FilePath $installer -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_test=0', 'Include_launcher=0' -Wait
            $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
            $py = Find-RealPython
        }
        if (-not $py) { throw "Python 3.10-3.13 install nahi ho paya. python.org se Python 3.12 install karke dobara chalao." }
    }
    Write-Host "  First-time setup: packages install ho rahe hain..." -ForegroundColor Cyan
    & $py -m venv .venv
    & $venvPy -m pip install --upgrade pip --quiet 2>$null
    & $venvPy -m pip install -r requirements.txt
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
& $venvPy app.py
