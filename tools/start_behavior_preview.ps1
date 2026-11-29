$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontend=Join-Path $root 'frontend'
$backend=Join-Path $root 'backend'
$run=[Guid]::NewGuid().ToString('N')
$folder=Join-Path $frontend ".runtime\behavior-preview\$run"
$used=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort)
$webPort=15190..15210 | Where-Object { $_ -notin $used } | Select-Object -First 1
$apiPort=18010..18029 | Where-Object { $_ -notin $used } | Select-Object -First 1
if (-not $webPort -or -not $apiPort) { throw 'No free behavior preview ports.' }
$webUrl="http://127.0.0.1:$webPort"
$apiUrl="http://127.0.0.1:$apiPort"
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$saved=@{}
foreach ($key in @('TEST_DATABASE_URL','TEST_REDIS_URL','E2E_RUN_ID','E2E_API_PORT','E2E_BEHAVIORS','E2E_MEDIA_TTL_SECONDS','DEV_API_PROXY_TARGET','VITE_ENABLE_BEHAVIORS')) {
    $saved[$key]=[Environment]::GetEnvironmentVariable($key)
}
try {
    docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Test database containers unavailable' }
    $password = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
    if ($LASTEXITCODE -ne 0 -or -not $password) { throw 'Test database password unavailable' }
    $encoded=[Uri]::EscapeDataString($password.Trim())
    $env:TEST_DATABASE_URL="postgresql+psycopg://fa26ai42_test:${encoded}@127.0.0.1:55432/fa26ai42_migration_test"
    $env:TEST_REDIS_URL='redis://127.0.0.1:56379/15'
    $env:E2E_RUN_ID=$run
    $env:E2E_API_PORT=[string]$apiPort
    $env:E2E_BEHAVIORS='1'
    $env:E2E_MEDIA_TTL_SECONDS='86400'
    $env:VITE_ENABLE_BEHAVIORS='1'
    $env:DEV_API_PROXY_TARGET=$apiUrl
    $relativeDist=".runtime/behavior-preview/$run/dist"
    Push-Location $frontend
    try {
        npm run build -- --outDir $relativeDist
        if ($LASTEXITCODE -ne 0) { throw 'Behavior preview build failed' }
    } finally { Pop-Location }
    $api=Start-Process -FilePath (Join-Path $backend '.venv\Scripts\python.exe') -ArgumentList @('scripts/run_browser_test_api.py') `
        -WorkingDirectory $backend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $folder 'api.stdout.log') -RedirectStandardError (Join-Path $folder 'api.stderr.log')
    $ui=Start-Process -FilePath (Get-Command node).Source -ArgumentList @('node_modules/vite/bin/vite.js','preview','--host','127.0.0.1','--port',[string]$webPort,'--strictPort','--outDir',$relativeDist) `
        -WorkingDirectory $frontend -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $folder 'ui.stdout.log') -RedirectStandardError (Join-Path $folder 'ui.stderr.log')
    [ordered]@{run=$run;url=$webUrl;api_port=$apiPort;api_pid=$api.Id;ui_pid=$ui.Id;schema="browser_$run";synthetic=$true} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $folder 'preview.json') -Encoding UTF8
    $folder | Set-Content -LiteralPath (Join-Path $frontend '.runtime\behavior-preview-current.txt') -Encoding UTF8
    foreach ($url in @("$apiUrl/health","$webUrl/login")) {
        $ready=$false
        for ($i=0;$i -lt 30;$i++) {
            try { if ((Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2).StatusCode -eq 200) { $ready=$true;break } } catch { }
            Start-Sleep -Milliseconds 500
        }
        if (-not $ready) { throw "Behavior preview startup failed: $url. See $folder" }
    }
    Write-Output "PASS isolated behavior preview: $webUrl"
} finally {
    foreach($key in $saved.Keys){[Environment]::SetEnvironmentVariable($key,$saved[$key])}
}
