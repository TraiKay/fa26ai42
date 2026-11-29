param(
    [string[]]$TestArguments = @('-q', 'tests/integration/test_event_groups.py'),
    [switch]$MigrationRoundTrip,
    [switch]$BrowserTests,
    [switch]$FullValidation
)
$ErrorActionPreference = 'Stop'
if ($FullValidation) {
    $TestArguments = @('-q', '--cov=fa26ai42_backend', '--cov-report=term-missing', '--cov-fail-under=100')
    $MigrationRoundTrip = $true
    $BrowserTests = $true
}
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backendRoot = Join-Path $reuseRoot 'backend'
$python = Join-Path $backendRoot '.venv\Scripts\python.exe'
$testSchema = 'alerts_task1b_20261125'
$savedDatabaseUrl = $env:DATABASE_URL
$savedTestDatabaseUrl = $env:TEST_DATABASE_URL
$savedTestRedisUrl = $env:TEST_REDIS_URL
$savedPgOptions = $env:PGOPTIONS
try {
    docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Không khởi động được container test.' }
    $testPassword = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($testPassword)) { throw 'Không đọc được bí mật DB test.' }
    $encodedPassword = [Uri]::EscapeDataString($testPassword.Trim())
    $env:TEST_DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${encodedPassword}@127.0.0.1:55432/fa26ai42_migration_test"
    $env:DATABASE_URL = $env:TEST_DATABASE_URL
    $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/12'
    $schemaSetup = @'
import os
import time
from sqlalchemy import create_engine, text
engine = create_engine(os.environ['TEST_DATABASE_URL'])
for attempt in range(30):
    try:
        with engine.begin() as connection:
            connection.execute(text('CREATE SCHEMA IF NOT EXISTS alerts_task1b_20261125'))
        break
    except Exception:
        if attempt == 29:
            raise RuntimeError('PostgreSQL test chưa sẵn sàng') from None
        time.sleep(1)
engine.dispose()
'@
    $schemaSetup | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Không tạo được schema test riêng.' }
    $env:PGOPTIONS = "-c search_path=$testSchema"
    Push-Location $backendRoot
    try {
        & $python -m compileall -q src scripts
        if ($LASTEXITCODE -ne 0) { throw 'Python compile thất bại.' }
        & $python '.\scripts\export_openapi.py'
        if ($LASTEXITCODE -ne 0) { throw 'OpenAPI export thất bại.' }
        node (Join-Path $reuseRoot 'tools\validate_contracts.mjs')
        if ($LASTEXITCODE -ne 0) { throw 'Contract validation thất bại.' }
        & $python -m alembic -c alembic.ini upgrade head
        if ($LASTEXITCODE -ne 0) { throw 'Migration test thất bại.' }
        & $python -m alembic -c alembic.ini check
        if ($LASTEXITCODE -ne 0) { throw 'Schema không khớp model.' }
        & $python -m pytest @TestArguments
        if ($LASTEXITCODE -ne 0) { throw 'Kiểm thử backend thất bại.' }
        if ($MigrationRoundTrip) {
            & $python -m alembic -c alembic.ini downgrade 76ad87b294e0
            if ($LASTEXITCODE -ne 0) { throw 'Downgrade schema test trống thất bại.' }
            & $python -m alembic -c alembic.ini upgrade head
            if ($LASTEXITCODE -ne 0) { throw 'Upgrade lại schema test thất bại.' }
            & $python -m alembic -c alembic.ini check
            if ($LASTEXITCODE -ne 0) { throw 'Schema sau round-trip không khớp model.' }
        }
        if ($BrowserTests) {
            Push-Location (Join-Path $reuseRoot 'frontend')
            try {
                npm run test:coverage
                if ($LASTEXITCODE -ne 0) { throw 'Frontend coverage thất bại.' }
                npm run build
                if ($LASTEXITCODE -ne 0) { throw 'Frontend build thất bại.' }
                npm run test:e2e
                if ($LASTEXITCODE -ne 0) { throw 'Browser regression thất bại.' }
            } finally { Pop-Location }
        }
    } finally { Pop-Location }
} finally {
    $env:DATABASE_URL = $savedDatabaseUrl
    $env:TEST_DATABASE_URL = $savedTestDatabaseUrl
    $env:TEST_REDIS_URL = $savedTestRedisUrl
    $env:PGOPTIONS = $savedPgOptions
}
