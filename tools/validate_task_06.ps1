$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$databaseUri = $env:TEST_DATABASE_URL -as [Uri]
$redisUri = $env:TEST_REDIS_URL -as [Uri]
if (
    -not $databaseUri -or -not $databaseUri.IsAbsoluteUri -or
    $databaseUri.Scheme -ne 'postgresql+psycopg' -or $databaseUri.Host -ne '127.0.0.1' -or
    $databaseUri.AbsolutePath -ne '/fa26ai42_migration_test' -or $databaseUri.Query
) {
    throw 'TEST_DATABASE_URL phải trỏ tới fa26ai42_migration_test trên 127.0.0.1. Validator chạy migration xuống và lên trên DB này.'
}
if (
    -not $redisUri -or -not $redisUri.IsAbsoluteUri -or
    $redisUri.Scheme -ne 'redis' -or $redisUri.Host -ne '127.0.0.1' -or
    $redisUri.AbsolutePath -ne '/12'
) {
    throw 'TEST_REDIS_URL phải trỏ tới Redis DB 12 trên 127.0.0.1, dành riêng cho kiểm thử.'
}

& (Join-Path $PSScriptRoot 'validate_task_06_4.ps1')
Push-Location -LiteralPath (Join-Path $reuseRoot 'frontend')
try {
    npm run test:e2e
    if ($LASTEXITCODE -ne 0) { throw "Playwright thất bại với exit code $LASTEXITCODE." }
} finally {
    Pop-Location
}

& (Join-Path $PSScriptRoot 'validate_task_05.ps1')
$previousFfmpegThreads = $env:OPENCV_FFMPEG_THREADS
try {
    $env:OPENCV_FFMPEG_THREADS = '1'
    & (Join-Path $PSScriptRoot 'validate_task_06_3.ps1')
    # Task 04 also runs validators for Tasks 01–03.
    & (Join-Path $PSScriptRoot 'validate_task_04.ps1')
} finally {
    $env:OPENCV_FFMPEG_THREADS = $previousFfmpegThreads
}
Write-Host 'Task 06 validation passed.' -ForegroundColor Green
