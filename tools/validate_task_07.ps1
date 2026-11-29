param(
    [string]$ComposeProject = 'fa26ai42-task76-test',
    [string]$EnvironmentFile,
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom
$task07Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$task07Python = Join-Path $task07Root 'backend/.venv/Scripts/python.exe'
if ($ComposeProject -notmatch '^fa26ai42-[a-z0-9-]+-test$') {
    throw 'Validator requires a dedicated fa26ai42-...-test Compose project.'
}
if (-not $EnvironmentFile) { $EnvironmentFile = Join-Path $task07Root 'infra/.runtime/task76.env' }
$EnvironmentFile = (Resolve-Path -LiteralPath $EnvironmentFile).Path
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $task07Root ('infra/.runtime/task76-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmssfff'))
}
$OutputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$task07PortLine = @(Get-Content -LiteralPath $EnvironmentFile | Where-Object { $_ -match '^WEB_PORT=[0-9]+$' })
if ($task07PortLine.Count -ne 1) { throw 'Environment must contain one numeric WEB_PORT.' }
$task07Port = [int]($task07PortLine[0] -replace '^WEB_PORT=', '')
if ($task07Port -lt 1024 -or $task07Port -gt 65535) { throw 'Invalid WEB_PORT.' }
$task07BaseUrl = 'http://127.0.0.1:' + $task07Port
$task07Compose = @('compose', '--env-file', $EnvironmentFile, '-p', $ComposeProject)

function Assert-Task07Exit {
    param([string]$Label)
    if ($LASTEXITCODE -ne 0) { throw "$Label failed with exit code $LASTEXITCODE" }
}

Push-Location -LiteralPath $task07Root
try {
    & docker @task07Compose config --quiet
    Assert-Task07Exit 'Compose configuration'
    $task07RawState = @(& docker @task07Compose ps --all --format json)
    Assert-Task07Exit 'Compose state'
    $task07State = @($task07RawState | ForEach-Object { $_ | ConvertFrom-Json })
    foreach ($task07Service in @('postgres', 'redis', 'backend', 'frontend', 'event-consumer', 'config-exporter', 'alert-worker', 'ai-worker')) {
        $task07Container = @($task07State | Where-Object { $_.Service -eq $task07Service })
        if ($task07Container.Count -ne 1 -or $task07Container[0].State -ne 'running' -or $task07Container[0].Health -ne 'healthy') {
            throw "Service is not healthy: $task07Service"
        }
    }
    $task07Migration = @($task07State | Where-Object { $_.Service -eq 'migrate' })
    if ($task07Migration.Count -ne 1 -or $task07Migration[0].State -ne 'exited' -or $task07Migration[0].ExitCode -ne 0) {
        throw 'Migration/bootstrap did not exit successfully.'
    }
    $task07State | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'services.json') -Encoding UTF8
    Write-Host 'PASS eight healthy services and migration/bootstrap'
    & node (Join-Path $PSScriptRoot 'validate_contracts.mjs')
    Assert-Task07Exit 'Contracts'
    & $task07Python (Join-Path $task07Root 'infra/validate_compose.py') --env-file $EnvironmentFile --base-url $task07BaseUrl --report (Join-Path $OutputDirectory 'smoke.json') --verify-reload
    Assert-Task07Exit 'Deployment smoke'
    foreach ($task07Component in @('backend', 'ai')) {
        $task07Service = if ($task07Component -eq 'ai') { 'ai-worker' } else { 'backend' }
        $task07Audit = Get-Content -Raw -LiteralPath (Join-Path $task07Root 'infra/audit_deployment.py') |
            & docker @task07Compose exec -T $task07Service python - $task07Component
        Assert-Task07Exit "$task07Component audit"
        $task07AuditObject = $task07Audit | ConvertFrom-Json
        if ($task07Component -eq 'backend' -and $task07AuditObject.applied_debounce_seconds -notcontains 1.3) {
            throw 'Latest runtime override is absent from event configuration snapshots.'
        }
        $task07AuditObject | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $OutputDirectory ($task07Component + '.json')) -Encoding UTF8
        Write-Host "PASS $task07Component audit: $task07Audit"
    }
    & node (Join-Path $task07Root 'infra/validate_browser.mjs') --env-file $EnvironmentFile --output-dir (Join-Path $OutputDirectory 'browser')
    Assert-Task07Exit 'Deployment browser'
} finally {
    Pop-Location
}
Write-Host "Task 07 artifacts: $OutputDirectory"
Write-Host 'Task 07 validation passed.' -ForegroundColor Green
