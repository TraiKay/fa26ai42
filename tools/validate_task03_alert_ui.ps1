param([switch]$SkipBrowser,[switch]$BrowserOnly,[string[]]$BrowserArguments=@(),[ValidateSet('.runtime/task03-dist','.runtime/task04-dist','.runtime/task05-dist','.runtime/task06-dist','.runtime/config-values-dist-20261126','.runtime/group-delete-d3-dist-20261126','.runtime/group-delete-d4-dist-20261126','.runtime/ui-en-vi-step1-dist','.runtime/ui-en-vi-step2-dist','.runtime/ui-en-vi-step3-dist','.runtime/ui-en-vi-step4-dist','.runtime/ui-en-vi-step5-dist','.runtime/demo-hidden-dist-20261129')][string]$DistDir='.runtime/task03-dist')
$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendRoot = Join-Path $reuseRoot 'frontend'
$savedDatabase = $env:TEST_DATABASE_URL
$savedRedis = $env:TEST_REDIS_URL
$savedDist = $env:E2E_DIST_DIR
try {
    Push-Location $frontendRoot
    try {
        if (-not $BrowserOnly) {
        npm run test:coverage
        if ($LASTEXITCODE -ne 0) { throw 'Frontend coverage failed.' }
        npm run build -- --outDir $DistDir
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
        node (Join-Path $reuseRoot 'tools\validate_contracts.mjs')
        if ($LASTEXITCODE -ne 0) { throw 'Contract validation failed.' }
        node (Join-Path $reuseRoot 'tools\validate_fe_spec.mjs')
        if ($LASTEXITCODE -ne 0) { throw 'FE_SPEC foundation validation failed.' }
        }
        if (-not $SkipBrowser) {
            docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
            if ($LASTEXITCODE -ne 0) { throw 'Test containers failed to start.' }
            $testPassword = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
            if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($testPassword)) { throw 'Test DB secret unavailable.' }
            $encodedPassword = [Uri]::EscapeDataString($testPassword.Trim())
            $env:TEST_DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${encodedPassword}@127.0.0.1:55432/fa26ai42_migration_test"
            $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/12'
            $env:E2E_DIST_DIR = $DistDir
            npm run test:e2e -- @BrowserArguments
            if ($LASTEXITCODE -ne 0) { throw 'Chrome E2E failed.' }
        }
    } finally { Pop-Location }
} finally {
    $env:TEST_DATABASE_URL = $savedDatabase
    $env:TEST_REDIS_URL = $savedRedis
    $env:E2E_DIST_DIR = $savedDist
}
