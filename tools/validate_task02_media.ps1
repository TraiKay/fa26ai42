param([switch]$DockerSmoke)
$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$aiRoot = Join-Path $reuseRoot 'ai-worker'
$python = Join-Path $aiRoot '.venv\Scripts\python.exe'
$runRoot = Join-Path $aiRoot '.runtime\task02-native-media'
New-Item -ItemType Directory -Force -Path $runRoot | Out-Null
$savedModelSmoke = $env:RUN_MULTI_CAMERA_MODEL
try {
    $env:RUN_MULTI_CAMERA_MODEL = '1'
    Push-Location $aiRoot
    try {
        & $python -m compileall -q app scripts
        if ($LASTEXITCODE -ne 0) { throw 'AI compile thất bại.' }
        & $python -m pytest -q tests --cov=app.media.evidence_manager --cov=app.media.browser_clip_writer --cov-branch --cov-report=term-missing --cov-fail-under=100
        if ($LASTEXITCODE -ne 0) { throw 'AI/media regression hoặc coverage thất bại.' }
        & $python -m scripts.smoke_event_media --output-root $runRoot --config (Join-Path $reuseRoot 'config\events.yaml') --fixture (Join-Path $reuseRoot 'docs\contracts\examples\event-start-v1.json')
        if ($LASTEXITCODE -ne 0) { throw 'Native media smoke thất bại.' }
    } finally { Pop-Location }
    $nativeReport = Get-Content -LiteralPath (Join-Path $runRoot 'media-report.json') -Raw | ConvertFrom-Json
    node (Join-Path $reuseRoot 'frontend\tools\check_event_clip.mjs') (Join-Path $runRoot $nativeReport.clip_path)
    if ($LASTEXITCODE -ne 0) { throw 'Chrome không phát/tua được clip Windows.' }
    if ($DockerSmoke) {
        & (Join-Path $PSScriptRoot 'test_task02_linux_media.ps1')
        $linuxRoot = Join-Path $aiRoot '.runtime\task02-linux-media'
        $linuxReport = Get-Content -LiteralPath (Join-Path $linuxRoot 'media-report.json') -Raw | ConvertFrom-Json
        node (Join-Path $reuseRoot 'frontend\tools\check_event_clip.mjs') (Join-Path $linuxRoot $linuxReport.clip_path)
        if ($LASTEXITCODE -ne 0) { throw 'Chrome không phát/tua được clip Linux.' }
    }
    & (Join-Path $PSScriptRoot 'validate_alert_groups.ps1') -TestArguments @('-q', '--cov=fa26ai42_backend', '--cov-report=term-missing', '--cov-fail-under=100') -BrowserTests
} finally {
    $env:RUN_MULTI_CAMERA_MODEL = $savedModelSmoke
}
Write-Output 'Task 2 media validation passed.'
