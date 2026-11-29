$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendRoot = Join-Path $reuseRoot 'frontend'
$backendRoot = Join-Path $reuseRoot 'backend'
if (-not (Test-Path (Join-Path $frontendRoot '.runtime\task04-dist\index.html'))) { throw 'Run validate_task04_alert_ui.ps1 first.' }
foreach ($taskPort in @(18004,15184)) {
    if (Get-NetTCPConnection -LocalPort $taskPort -State Listen -ErrorAction SilentlyContinue) { throw "Port $taskPort is already in use." }
}
$taskRun = [Guid]::NewGuid().ToString('N')
$taskRuntime = Join-Path $frontendRoot ".runtime\task04-preview\$taskRun"
New-Item -ItemType Directory -Force -Path $taskRuntime | Out-Null
$taskEnvKeys = @('TEST_DATABASE_URL','TEST_REDIS_URL','E2E_RUN_ID','E2E_API_PORT','DEV_API_PROXY_TARGET','E2E_MEDIA_TTL_SECONDS')
$taskSavedEnv = @{}
foreach ($taskKey in $taskEnvKeys) { $taskSavedEnv[$taskKey] = [Environment]::GetEnvironmentVariable($taskKey) }
try {
    docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Test containers are unavailable.' }
    $taskPassword = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($taskPassword)) { throw 'Test DB secret unavailable.' }
    $taskEncodedPassword = [Uri]::EscapeDataString($taskPassword.Trim())
    $env:TEST_DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${taskEncodedPassword}@127.0.0.1:55432/fa26ai42_migration_test"
    $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/12'
    $env:E2E_RUN_ID = $taskRun
    $env:E2E_API_PORT = '18004'
    $env:E2E_MEDIA_TTL_SECONDS = '86400'
    $taskApi = Start-Process -FilePath (Join-Path $backendRoot '.venv\Scripts\python.exe') -ArgumentList @('scripts/run_browser_test_api.py') -WorkingDirectory $backendRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $taskRuntime 'api.stdout.log') -RedirectStandardError (Join-Path $taskRuntime 'api.stderr.log')
    $env:DEV_API_PROXY_TARGET = 'http://127.0.0.1:18004'
    $taskUi = Start-Process -FilePath (Get-Command node).Source -ArgumentList @('node_modules/vite/bin/vite.js','preview','--host','127.0.0.1','--port','15184','--strictPort','--outDir','.runtime/task04-dist') -WorkingDirectory $frontendRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $taskRuntime 'ui.stdout.log') -RedirectStandardError (Join-Path $taskRuntime 'ui.stderr.log')
    $taskManifest = [ordered]@{run_id=$taskRun;url='http://127.0.0.1:15184';api_url='http://127.0.0.1:18004';api_pid=$taskApi.Id;ui_pid=$taskUi.Id;schema="browser_$taskRun";username='e2e-guard';admin_username='e2e-admin';test_password="e2e-$taskRun";synthetic_media=$true;created_at=[DateTime]::UtcNow.ToString('o')}
    $taskManifest | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $taskRuntime 'preview.json') -Encoding UTF8
    $taskRuntime | Set-Content -LiteralPath (Join-Path $frontendRoot '.runtime\task04-preview-current.txt') -Encoding UTF8
    Write-Output 'Task 4 test preview: http://127.0.0.1:15184'
    Write-Output "Test login and process IDs: $taskRuntime\preview.json"
} finally {
    foreach ($taskKey in $taskEnvKeys) { [Environment]::SetEnvironmentVariable($taskKey,$taskSavedEnv[$taskKey]) }
}
