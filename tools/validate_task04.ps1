param([switch]$SkipDocker,[switch]$BrowserOnly)
$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$savedModel = $env:RUN_MULTI_CAMERA_MODEL
try {
    if (-not $BrowserOnly) {
        $env:RUN_MULTI_CAMERA_MODEL = '1'
        Push-Location (Join-Path $reuseRoot 'ai-worker')
        try {
            & '.\.venv\Scripts\python.exe' -m compileall -q app scripts
            if ($LASTEXITCODE -ne 0) { throw 'AI compile failed.' }
            & '.\.venv\Scripts\python.exe' -m pytest -q tests --cov=app.config.events_config --cov=app.events.security_event_engine --cov=app.runtime_config --cov=app.media.evidence_manager --cov=app.media.browser_clip_writer --cov-branch --cov-report=term-missing --cov-fail-under=100
            if ($LASTEXITCODE -ne 0) { throw 'AI regression/critical coverage failed.' }
        } finally { Pop-Location }
        & (Join-Path $PSScriptRoot 'validate_alert_groups.ps1') -TestArguments @('-q','--cov=fa26ai42_backend','--cov-report=term-missing','--cov-fail-under=100')
        & (Join-Path $PSScriptRoot 'validate_task03_alert_ui.ps1') -SkipBrowser -DistDir '.runtime/task04-dist'
        if (-not $SkipDocker) { & (Join-Path $PSScriptRoot 'validate_task04_linux.ps1') }
    }
    & (Join-Path $PSScriptRoot 'validate_task03_alert_ui.ps1') -BrowserOnly -DistDir '.runtime/task04-dist'
} finally { $env:RUN_MULTI_CAMERA_MODEL = $savedModel }
Write-Output 'Task 4 validation passed.'
