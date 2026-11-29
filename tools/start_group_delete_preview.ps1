$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendRoot = Join-Path $reuseRoot 'frontend'
$backendRoot = Join-Path $reuseRoot 'backend'
$python = Join-Path $backendRoot '.venv\Scripts\python.exe'
if (-not (Test-Path (Join-Path $frontendRoot '.runtime\group-delete-d3-dist-20261126\index.html'))) { throw 'Build the D3 bundle first.' }
foreach ($previewPort in @(18007,15187)) {
    if (Get-NetTCPConnection -LocalPort $previewPort -State Listen -ErrorAction SilentlyContinue) { throw "Preview port $previewPort is already in use." }
}
$previewRun = [Guid]::NewGuid().ToString('N')
$previewRuntime = Join-Path $frontendRoot ".runtime\group-delete-preview\$previewRun"
New-Item -ItemType Directory -Force -Path $previewRuntime | Out-Null
$previewKeys = @('TEST_DATABASE_URL','TEST_REDIS_URL','E2E_RUN_ID','E2E_API_PORT','DEV_API_PROXY_TARGET','E2E_MEDIA_TTL_SECONDS')
$previewSaved = @{}
foreach ($previewKey in $previewKeys) { $previewSaved[$previewKey] = [Environment]::GetEnvironmentVariable($previewKey) }
try {
    docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Test containers unavailable.' }
    $previewPassword = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($previewPassword)) { throw 'Test DB secret unavailable.' }
    $previewEncoded = [Uri]::EscapeDataString($previewPassword.Trim())
    $env:TEST_DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${previewEncoded}@127.0.0.1:55432/fa26ai42_migration_test"
    $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/12'
    $env:E2E_RUN_ID = $previewRun
    $env:E2E_API_PORT = '18007'
    $env:E2E_MEDIA_TTL_SECONDS = '86400'
    $previewApi = Start-Process -FilePath $python -ArgumentList @('scripts/run_browser_test_api.py') -WorkingDirectory $backendRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $previewRuntime 'api.stdout.log') -RedirectStandardError (Join-Path $previewRuntime 'api.stderr.log')
    $env:DEV_API_PROXY_TARGET = 'http://127.0.0.1:18007'
    $previewUi = Start-Process -FilePath (Get-Command node).Source -ArgumentList @('node_modules/vite/bin/vite.js','preview','--host','127.0.0.1','--port','15187','--strictPort','--outDir','.runtime/group-delete-d3-dist-20261126') -WorkingDirectory $frontendRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $previewRuntime 'ui.stdout.log') -RedirectStandardError (Join-Path $previewRuntime 'ui.stderr.log')
    $previewManifest = [ordered]@{run_id=$previewRun;url='http://127.0.0.1:15187';api_url='http://127.0.0.1:18007';api_pid=$previewApi.Id;ui_pid=$previewUi.Id;schema="browser_$previewRun";admin_username='e2e-admin';guard_username='e2e-guard';test_password="e2e-$previewRun";synthetic=$true;created_at=[DateTime]::UtcNow.ToString('o')}
    $previewManifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $previewRuntime 'preview.json') -Encoding UTF8
    $previewRuntime | Set-Content -LiteralPath (Join-Path $frontendRoot '.runtime\group-delete-preview-current.txt') -Encoding UTF8
    $previewReady = $false
    for ($previewAttempt=0; $previewAttempt -lt 30; $previewAttempt++) {
        try {
            if ((Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:18007/health' -TimeoutSec 2).StatusCode -eq 200) { $previewReady=$true;break }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $previewReady) { throw 'Preview API not ready; retain logs/process manifest for inspection.' }
    Push-Location $backendRoot
    try {
        $previewFixtureJson = & $python 'scripts/seed_group_delete_browser.py'
        if ($LASTEXITCODE -ne 0) { throw 'Preview fixture failed.' }
    } finally { Pop-Location }
    $previewFixtureJson | Set-Content -LiteralPath (Join-Path $previewRuntime 'fixture.json') -Encoding UTF8
    $previewFixture = $previewFixtureJson | ConvertFrom-Json
    $previewSession = Invoke-RestMethod -Uri 'http://127.0.0.1:18007/api/v1/auth/token' -Method Post -ContentType 'application/json' -Body (@{username='e2e-admin';password="e2e-$previewRun"} | ConvertTo-Json)
    $previewHeaders = @{Authorization="Bearer $($previewSession.access_token)"}
    foreach ($previewGroup in $previewFixture.groups) {
        if ($previewGroup.name -eq 'pending') { continue }
        $previewTarget = 'http://127.0.0.1:18007/api/v1/events/groups/' + $previewGroup.group_id
        $previewCurrent = Invoke-RestMethod -Uri $previewTarget -Headers $previewHeaders
        Invoke-RestMethod -Uri $previewTarget -Headers $previewHeaders -Method Patch -ContentType 'application/json' -Body (@{operation_id=[Guid]::NewGuid().ToString();expected_revision=$previewCurrent.revision;expected_pending_count=$previewCurrent.pending_count;handling_status='resolved'} | ConvertTo-Json) | Out-Null
    }
    Write-Output 'PASS D3 synthetic preview ready: http://127.0.0.1:15187 (API 18007; application 18082 unchanged)'
    Write-Output "Test-only login and PIDs: $previewRuntime\preview.json"
} finally {
    foreach ($previewKey in $previewKeys) { [Environment]::SetEnvironmentVariable($previewKey,$previewSaved[$previewKey]) }
}
