$ErrorActionPreference = 'Stop'

$desktopRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonExe = Join-Path $desktopRoot '.venv\Scripts\python.exe'
$pyinstallerExe = Join-Path $desktopRoot '.venv\Scripts\pyinstaller.exe'

if (-not (Test-Path $pythonExe) -or -not (Test-Path $pyinstallerExe)) {
    throw 'Thieu desktop\.venv. Hay chay "uv sync --locked --offline --group dev" trong thu muc desktop truoc.'
}

Push-Location $desktopRoot
try {
    & $pythonExe -m pytest --cov=fa26ai42_desktop --cov-report=term-missing --cov-fail-under=100
    if ($LASTEXITCODE -ne 0) {
        throw 'Unit test hoac coverage desktop khong dat 100%.'
    }

    & $pyinstallerExe `
        --noconfirm `
        --clean `
        --onefile `
        --windowed `
        --name FA26AI42-Desktop `
        --paths src `
        --collect-data webview `
        --collect-binaries webview `
        --collect-all clr_loader `
        --hidden-import webview.platforms.edgechromium `
        --hidden-import webview.platforms.winforms `
        --distpath dist `
        --workpath .runtime\pyinstaller-work `
        --specpath .runtime\pyinstaller-spec `
        src\fa26ai42_desktop\app.py
    if ($LASTEXITCODE -ne 0) {
        throw 'PyInstaller dong goi that bai.'
    }

    $exePath = Join-Path $desktopRoot 'dist\FA26AI42-Desktop.exe'
    if (-not (Test-Path $exePath)) {
        throw 'Khong tim thay FA26AI42-Desktop.exe sau khi build.'
    }

    $hash = (Get-FileHash -Path $exePath -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -Path ($exePath + '.sha256') -Value "$hash *FA26AI42-Desktop.exe" -Encoding Ascii
    $sizeBytes = (Get-Item $exePath).Length
    Write-Output "PASS build_exe path=$exePath bytes=$sizeBytes sha256=$hash"
}
finally {
    Pop-Location
}

